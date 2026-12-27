import { useEffect, useId, useState } from "react";
import { toast } from "sonner";
import { ApiError, type Preferences, savePreferences, type WorkMode } from "../../api";
import {
  Confirm,
  fromLines,
  listError,
  type Question,
  SaveBar,
  TextField,
  toLines,
  useSave,
} from "../../components/form";
import { Section } from "../../components/page";
import { Checkbox } from "../../components/ui/checkbox";
import { Label } from "../../components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";

const WORK_MODES: [WorkMode, string][] = [
  ["onsite", "On site"],
  ["hybrid", "Hybrid"],
  ["remote", "Remote"],
];

const toForm = (data: Preferences) => ({
  roles: toLines(data.roles),
  locations: toLines(data.locations),
  work_modes: data.work_modes,
  minimum: data.salary ? String(data.salary.minimum) : "",
  currency: data.salary?.currency ?? "LKR",
  period: data.salary?.period ?? "month",
  countries: toLines(data.eligibility.countries),
  relocate: { true: "yes", false: "no", null: "unknown" }[
    String(data.eligibility.willing_to_relocate) as "true" | "false" | "null"
  ],
});
type Form = ReturnType<typeof toForm>;

function fromForm(form: Form): Preferences {
  const digits = form.minimum.replace(/[\s,]/g, "");
  if (digits && !/^\d+$/.test(digits)) {
    throw new ApiError("", { "salary.minimum": "Enter a whole number, such as 150000" });
  }
  return {
    roles: fromLines(form.roles),
    locations: fromLines(form.locations),
    work_modes: WORK_MODES.map(([mode]) => mode).filter((mode) => form.work_modes.includes(mode)),
    salary: digits
      ? {
          minimum: Number(digits),
          currency: form.currency.trim().toUpperCase(),
          period: form.period,
        }
      : null,
    eligibility: {
      countries: fromLines(form.countries),
      willing_to_relocate: form.relocate === "unknown" ? null : form.relocate === "yes",
    },
  };
}

export function PreferencesForm({
  initial,
  onDirtyChange,
}: {
  initial: Preferences;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [saved, setSaved] = useState(initial);
  const [form, setForm] = useState(() => toForm(initial));
  const [question, setQuestion] = useState<Question | null>(null);
  const { form: formRef, saving, message, errors, save, clear } = useSave();
  const id = useId();

  const dirty = JSON.stringify(form) !== JSON.stringify(toForm(saved));
  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange]);

  const set = <K extends keyof Form>(key: K, value: Form[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  function reset(to: Preferences) {
    setSaved(to);
    setForm(toForm(to));
    clear();
  }

  return (
    <>
      <form
        ref={formRef}
        aria-label="Job preferences"
        noValidate
        className="space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          void save(async () => {
            reset(await savePreferences(fromForm(form)));
            toast("Preferences saved.");
          });
        }}
      >
        <Section title="The work you want">
          <div className="space-y-4">
            <TextField
              label="Job titles"
              hint="One per line, such as Software Engineer."
              multiline
              value={form.roles}
              error={listError(errors, "roles", form.roles)}
              onChange={(value) => set("roles", value)}
            />
            <TextField
              label="Preferred locations"
              hint="One per line, such as Colombo."
              multiline
              value={form.locations}
              error={listError(errors, "locations", form.locations)}
              onChange={(value) => set("locations", value)}
            />
            <fieldset>
              <legend className="text-sm font-medium">Ways of working</legend>
              <div className="mt-2 flex flex-wrap gap-x-6 gap-y-3">
                {WORK_MODES.map(([mode, label]) => (
                  <div key={mode} className="flex items-center gap-2">
                    <Checkbox
                      id={`${id}-${mode}`}
                      checked={form.work_modes.includes(mode)}
                      onCheckedChange={(checked) =>
                        set(
                          "work_modes",
                          WORK_MODES.map(([key]) => key).filter((key) =>
                            key === mode ? checked === true : form.work_modes.includes(key),
                          ),
                        )
                      }
                    />
                    <Label htmlFor={`${id}-${mode}`}>{label}</Label>
                  </div>
                ))}
              </div>
            </fieldset>
          </div>
        </Section>

        <Section title="Minimum salary">
          <div className="grid items-end gap-4 sm:grid-cols-3">
            <TextField
              label="Amount"
              inputMode="numeric"
              value={form.minimum}
              error={errors["salary.minimum"]}
              onChange={(value) => set("minimum", value)}
            />
            <TextField
              label="Currency code"
              value={form.currency}
              error={errors["salary.currency"] && "Use three letters, such as LKR or USD"}
              onChange={(value) => set("currency", value)}
            />
            <Choice
              label="Paid per"
              value={form.period}
              options={{ month: "Month", year: "Year" }}
              onChange={(value) => set("period", value)}
            />
          </div>
          <p className="mt-3 text-sm text-muted-foreground">
            Leave the amount empty if you have no minimum.
          </p>
        </Section>

        <Section title="Where you can work">
          <div className="space-y-4">
            <TextField
              label="Countries where you can work without sponsorship"
              hint="One per line."
              multiline
              value={form.countries}
              error={listError(errors, "eligibility.countries", form.countries)}
              onChange={(value) => set("countries", value)}
            />
            <Choice
              label="Willing to relocate"
              value={form.relocate}
              options={{ unknown: "Not stated", yes: "Yes", no: "No" }}
              onChange={(value) => set("relocate", value)}
            />
          </div>
        </Section>

        <SaveBar
          label="Save preferences"
          saving={saving}
          dirty={dirty}
          message={message}
          onDiscard={() =>
            setQuestion({
              title: "Discard your changes?",
              text: "The form will go back to your saved preferences.",
              confirm: "Discard",
              cancel: "Keep editing",
              onConfirm: () => reset(saved),
            })
          }
        >
          Everything here is optional.
        </SaveBar>
      </form>
      <Confirm question={question} close={() => setQuestion(null)} />
    </>
  );
}

function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: Record<T, string>;
  onChange: (value: T) => void;
}) {
  const id = useId();
  return (
    <div>
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={(next) => onChange(next as T)}>
        <SelectTrigger id={id} className="mt-2 w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper">
          {(Object.entries(options) as [T, string][]).map(([key, text]) => (
            <SelectItem key={key} value={key}>
              {text}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
