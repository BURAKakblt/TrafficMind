"""Small, CPU-compatible DQN variants for the V2 experiment."""

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from stable_baselines3.common.buffers import ReplayBuffer
from stable_baselines3.dqn.policies import DQNPolicy, QNetwork

from reinforcement_learning.training.train import BudgetDQN


def double_next_values(online: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    return target.gather(1, online.argmax(dim=1, keepdim=True))


class DoubleDQN(BudgetDQN):
    """SB3 replay/training lifecycle with the Double DQN bootstrap target."""

    def train(self, gradient_steps: int, batch_size: int = 100) -> None:
        self.policy.set_training_mode(True)
        self._update_learning_rate(self.policy.optimizer)
        losses = []
        for _ in range(gradient_steps):
            replay = self.replay_buffer.sample(batch_size, env=self._vec_normalize_env)
            discounts = self.gamma if replay.discounts is None else replay.discounts
            with torch.no_grad():
                nxt = double_next_values(self.q_net(replay.next_observations),
                                         self.q_net_target(replay.next_observations))
                target = replay.rewards + (1 - replay.dones) * discounts * nxt
            actual = self.q_net(replay.observations).gather(1, replay.actions.long())
            loss = F.smooth_l1_loss(actual, target)
            self.policy.optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
            self.policy.optimizer.step()
            losses.append(loss.item())
        self._n_updates += gradient_steps
        self.logger.record("train/n_updates", self._n_updates, exclude="tensorboard")
        self.logger.record("train/loss", float(np.mean(losses)))


class DuelingQNetwork(QNetwork):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.q_net = nn.Sequential(*list(self.q_net.children())[:-1])
        hidden = self.net_arch[-1] if self.net_arch else self.features_dim
        self.value = nn.Linear(hidden, 1)
        self.advantage = nn.Linear(hidden, int(self.action_space.n))

    def forward(self, obs):
        latent = self.q_net(self.extract_features(obs, self.features_extractor))
        advantage = self.advantage(latent)
        return self.value(latent) + advantage - advantage.mean(dim=1, keepdim=True)


class DuelingPolicy(DQNPolicy):
    def make_q_net(self):
        kwargs = self._update_features_extractor(self.net_args, features_extractor=None)
        return DuelingQNetwork(**kwargs).to(self.device)


class PriorityReplay(ReplayBuffer):
    """Proportional replay for one environment, with importance correction."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.n_envs != 1 or self.optimize_memory_usage:
            raise ValueError("V2 priority replay requires one env and separate next observations")
        self.priorities = np.ones(self.buffer_size, dtype=np.float64)
        self.highest = 1.0

    def add(self, *args, **kwargs):
        self.priorities[self.pos] = self.highest
        super().add(*args, **kwargs)

    def weighted_sample(self, batch_size, env, beta):
        masses = self.priorities[:self.size()] ** .6
        probabilities = masses / masses.sum()
        indices = np.random.choice(len(masses), size=batch_size, p=probabilities)
        weights = (probabilities[indices] / probabilities.min()) ** -beta
        return self._get_samples(indices, env), indices, self.to_torch(weights.astype(np.float32)).view(-1, 1)

    def update_priorities(self, indices, errors):
        priorities = np.abs(errors) + 1e-5
        self.priorities[indices] = priorities
        self.highest = max(self.highest, float(priorities.max()))


class PrioritizedDQN(BudgetDQN):
    """Evaluate a vanilla bootstrap with only the replay distribution changed."""

    def train(self, gradient_steps: int, batch_size: int = 100) -> None:
        self.policy.set_training_mode(True)
        self._update_learning_rate(self.policy.optimizer)
        losses = []
        beta = 1 - .6 * max(0, self._current_progress_remaining)
        for _ in range(gradient_steps):
            replay, indices, weights = self.replay_buffer.weighted_sample(batch_size, self._vec_normalize_env, beta)
            discounts = self.gamma if replay.discounts is None else replay.discounts
            with torch.no_grad():
                nxt = self.q_net_target(replay.next_observations).max(dim=1, keepdim=True).values
                target = replay.rewards + (1 - replay.dones) * discounts * nxt
            actual = self.q_net(replay.observations).gather(1, replay.actions.long())
            loss = (weights * F.smooth_l1_loss(actual, target, reduction="none")).mean()
            self.policy.optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(self.policy.parameters(), self.max_grad_norm)
            self.policy.optimizer.step()
            self.replay_buffer.update_priorities(indices, (actual - target).detach().cpu().numpy().ravel())
            losses.append(loss.item())
        self._n_updates += gradient_steps
        self.logger.record("train/n_updates", self._n_updates, exclude="tensorboard")
        self.logger.record("train/loss", float(np.mean(losses)))
