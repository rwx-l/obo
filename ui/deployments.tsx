import { useEffect, useState } from "react";
import { call } from "./api";

export function SkillConflicts({ name }: { name: string }) {
  const [warning, show] = useState("");
  useEffect(() => {
    let active = true;
    call("deployments").then(
      ({ projects, rows }) => {
        if (!active) return;
        const copies = rows.filter((row) => row.name === name);
        const conflicts = projects.filter((p) =>
          copies.some((row) => row.cells[p.path]?.conflict),
        );
        const warnings = [];
        if (conflicts.length)
          warnings.push(
            "Multiple skills named " +
              name +
              " are installed in " +
              conflicts.map((p) => p.path).join(", ") +
              ".",
          );
        if (copies.some((r) => r.versions > 1))
          warnings.push(
            "Saved projects use different versions of this skill. Check the target path before applying.",
          );
        if (projects.some((p) => p.warnings.length))
          warnings.push("Some skill folders could not be checked.");
        show(warnings.join(" "));
      },
      () => {
        if (active) show("Could not check for conflicting skill copies.");
      },
    );
    return () => {
      active = false;
    };
  }, [name]);
  return warning ? <p className="notice">{warning}</p> : null;
}
