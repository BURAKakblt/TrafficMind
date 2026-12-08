import assert from "node:assert/strict";
import { test } from "node:test";
import type { ControllerInfo } from "../src/types/api.ts";
import { unavailableShort, unavailableText } from "../src/utils/controllers.ts";
import { cleanDescription, phaseAxis } from "../src/utils/labels.ts";
import { lightColor } from "../src/utils/signal.ts";

test("internal stage references are removed from backend descriptions", () => {
  assert.equal(
    cleanDescription("Orta-yoğun trafik içinde belirli bir anda tek ambulans girişi. Giriş yönü, zamanı ve dönüşü yapılandırılabilir; öncelik algoritması B06'da eklenecektir."),
    "Orta-yoğun trafik içinde belirli bir anda tek ambulans girişi. Giriş yönü, zamanı ve dönüşü yapılandırılabilir.",
  );
  assert.equal(cleanDescription("Dört yönde eşit, orta yoğunlukta talep; %5 otobüs."), "Dört yönde eşit, orta yoğunlukta talep; %5 otobüs.");
  assert.equal(cleanDescription(undefined), "");
});

test("SUMO link state characters map to light colours", () => {
  assert.equal(lightColor("G"), "green");
  assert.equal(lightColor("g"), "green-minor");
  assert.equal(lightColor("y"), "yellow");
  assert.equal(lightColor("r"), "red");
  assert.equal(lightColor("o"), "off");
  assert.equal(lightColor(undefined), "off");
});

test("phase axis comes from the backend phase name", () => {
  assert.equal(phaseAxis("north-south-green"), "Kuzey–Güney");
  assert.equal(phaseAxis("east-west-green:all_red"), "Doğu–Batı");
  assert.equal(phaseAxis("all-red-1"), null);
});

test("availability text comes from the backend, not from controller ids", () => {
  const base: ControllerInfo = {
    controller_id: "standard_dqn", display_name: "Standard DQN", description: "-", available: false,
    unavailable_reason: "not implemented yet: the DQN controller and a trained model must be registered", parameters: {},
  };
  assert.match(unavailableText(base) ?? "", /Henüz kullanılamıyor/);
  assert.equal(unavailableShort(base), "Eğitilmiş model henüz kayıtlı değil");
  assert.equal(unavailableText({ ...base, available: true }), null);
  assert.equal(unavailableShort({ ...base, unavailable_reason: "model missing" }), "Şu anda kullanılamıyor");
});
