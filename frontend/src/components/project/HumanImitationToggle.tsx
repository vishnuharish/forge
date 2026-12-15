import { Keyboard } from "lucide-react";
import type { useHumanImitation } from "../../lib/useHumanImitation";

interface Props {
  setting: ReturnType<typeof useHumanImitation>;
  running: boolean;
}

export default function HumanImitationToggle({ setting, running }: Props) {
  return (
    <label
      className="mr-2 flex cursor-pointer items-center gap-1.5 text-xs"
      title={
        setting.error
          ? "Couldn't load this project's setting. Reload the page to try again."
          : "On: agents type code live, the code tab follows them, and each file gets its own commit. " +
            "Off: files appear when written, with one commit per build and per fix round. " +
            (running ? "Applies from the next build." : "")
      }
    >
      <input
        type="checkbox"
        checked={setting.value ?? false}
        disabled={setting.value === null}
        onChange={(e) => setting.toggle(e.target.checked)}
        className="accent-indigo-500 disabled:opacity-40"
      />
      <Keyboard className="h-4 w-4" /> Human imitation
    </label>
  );
}
