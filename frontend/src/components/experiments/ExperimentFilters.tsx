import type { ExperimentGroupInfo } from "../../types/api";
import { fmtDateTime } from "../../utils/format";
import { Field } from "../live/controls/Field";

export interface FilterValues {
  groupId: string;
  scenarioId: string;
  controllerId: string;
  seed: string;
  priority: "main" | "all" | "on" | "off";
  reference: string;
}

interface Props {
  groups: ExperimentGroupInfo[];
  group: ExperimentGroupInfo | undefined;
  values: FilterValues;
  onChange: (values: FilterValues) => void;
  scenarioTitle: (id: string) => string;
  controllerName: (id: string) => string;
}

export function ExperimentFilters({ groups, group, values, onChange, scenarioTitle, controllerName }: Props) {
  const set = <K extends keyof FilterValues>(key: K, value: FilterValues[K]) => onChange({ ...values, [key]: value });
  return (
    <div className="filter-bar">
      <Field label="Deney grubu" htmlFor="f-group">
        <select id="f-group" className="input" value={values.groupId}
          onChange={(e) => onChange({ ...values, groupId: e.target.value, scenarioId: "", controllerId: "", seed: "",
            priority: ["s10-final-v1", "v2-final-v1"].includes(e.target.value) ? "main" : "all",
            reference: e.target.value === "v2-final-v1" ? "human_centric_dqn" : "fixed_time" })}>
          {groups.map((g) => (
            <option key={g.group_id} value={g.group_id}>
              {g.group_id} ({g.successful}/{g.runs} başarılı{g.created_at ? ` · ${fmtDateTime(g.created_at)}` : ""})
            </option>
          ))}
        </select>
      </Field>
      <Field label="Trafik seed’i" htmlFor="f-seed">
        <select id="f-seed" className="input" value={values.seed} onChange={(e) => set("seed", e.target.value)}>
          <option value="">Tüm seed’ler</option>
          {group?.seeds.map((seed) => <option key={seed} value={seed}>{seed}</option>)}
        </select>
      </Field>
      <Field label="Senaryo" htmlFor="f-scenario">
        <select id="f-scenario" className="input" value={values.scenarioId} onChange={(e) => set("scenarioId", e.target.value)}>
          <option value="">Tüm senaryolar</option>
          {group?.scenarios.map((s) => <option key={s} value={s}>{scenarioTitle(s)}</option>)}
        </select>
      </Field>
      <Field label="Algoritma" htmlFor="f-controller">
        <select id="f-controller" className="input" value={values.controllerId} onChange={(e) => set("controllerId", e.target.value)}>
          <option value="">Tüm algoritmalar</option>
          {group?.controllers.map((c) => <option key={c} value={c}>{controllerName(c)}</option>)}
        </select>
      </Field>
      <Field label="Ambulans önceliği" htmlFor="f-priority">
        <select id="f-priority" className="input" value={values.priority} onChange={(e) => set("priority", e.target.value as FilterValues["priority"])}>
          {group && ["s10-final-v1", "v2-final-v1"].includes(group.group_id) && <option value="main">Ana deney paneli</option>}
          <option value="all">Açık ve kapalı</option>
          <option value="on">Yalnızca açık</option>
          <option value="off">Yalnızca kapalı</option>
        </select>
      </Field>
      <Field label="Referans algoritma" htmlFor="f-reference" hint="Yüzde değişimler buna göre hesaplanır">
        <select id="f-reference" className="input" value={values.reference} onChange={(e) => set("reference", e.target.value)}>
          {[...new Set([values.reference, ...(group?.controllers ?? [])])].map((c) => (
            <option key={c} value={c}>{controllerName(c)}</option>
          ))}
        </select>
      </Field>
    </div>
  );
}
