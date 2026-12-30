/// <reference types="vite/client" />
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import Markdown from "markdown-to-jsx";
import { ArrowLeft, BookOpen, X } from "lucide-react";
import source from "../docs/user-manual.md?raw";
import "./manual.css";

// The same level-two headings form the printed and offline tables of contents.
const topics = source
  .replace(/\r\n/g, "\n")
  .split(/^## /m)
  .slice(1)
  .map((section) => {
    const firstLine = section.indexOf("\n");
    const title = section.slice(0, firstLine).trim();
    return {
      title,
      anchor: "#" + title.toLowerCase().replace(/ /g, "-"),
      body: section.slice(firstLine).trim(),
      search: section.replace(/[*`]/g, "").replace(/\s+/g, " ").toLowerCase(),
    };
  });

// Direction cards use the first paragraph of their matching manual topic.
export function cardSummary(title: string) {
  return topics
    .find((topic) => topic.title === title)
    ?.body.split("\n\n", 1)[0];
}

export function Manual({
  initial,
  close,
  practice,
  resume,
}: {
  initial: string;
  close: () => void;
  practice: () => void;
  resume: boolean;
}) {
  const [topic, select] = useState(
    () => topics.find((item) => item.title === initial) ?? topics[0],
  );
  const [query, search] = useState("");
  const [trail, remember] = useState<typeof topics>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const active = useRef<HTMLButtonElement>(null);
  const words = query.trim().toLowerCase().split(/\s+/);
  const matches = topics.filter((item) =>
    words.every((word) => item.search.includes(word)),
  );
  useLayoutEffect(() => {
    heading.current?.focus({ preventScroll: true });
    active.current?.scrollIntoView({ block: "nearest" });
  }, [topic]);
  function open(next: typeof topic) {
    search("");
    if (next === topic) return;
    remember([...trail, topic]);
    select(next);
  }
  function Link({ href, children }: { href?: string; children?: ReactNode }) {
    const target = topics.find((t) => t.anchor === href);
    return target ? (
      <button className="manualJump" onClick={() => open(target)}>
        {children}
      </button>
    ) : (
      <span>{children} in the project README</span>
    );
  }
  return (
    <>
      <header>
        <BookOpen />
        <h2>User manual</h2>
        <span className="spacer" />
        <button className="link" onClick={practice}>
          {resume ? "Back to tutorial" : "Start tutorial"}
        </button>
        <button className="icon" aria-label="Close manual" onClick={close}>
          <X />
        </button>
      </header>
      <div className="tutorialBody manualBody">
        <div className="manualIndex">
          <input
            type="search"
            aria-label="Search manual"
            placeholder="Search manual"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
          <div className="scroll" role="group" aria-label="Manual topics">
            {matches.map((item) => (
              <button
                key={item.title}
                aria-current={item === topic ? "page" : undefined}
                ref={item === topic ? active : undefined}
                onClick={() => open(item)}
              >
                {item.title}
              </button>
            ))}
            {!matches.length && (
              <p role="status">
                No matching topics. Try “fix”, “scan” or “verification”.
              </p>
            )}
          </div>
        </div>
        <article
          key={topic.title}
          aria-label={topic.title}
          className="scroll manualText"
        >
          <h3 tabIndex={-1} ref={heading}>
            {topic.title}
          </h3>
          <Markdown
            options={{
              disableParsingRawHTML: true,
              overrides: { a: Link, h3: "h4" },
            }}
          >
            {topic.body}
          </Markdown>
        </article>
      </div>
      <footer>
        <button
          disabled={!trail.length}
          className="link"
          onClick={() => {
            select(trail[trail.length - 1]);
            remember(trail.slice(0, -1));
            search("");
          }}
        >
          <ArrowLeft /> Back
        </button>
        <span className="spacer">Available offline</span>
        <button className="primary" onClick={close}>
          Done
        </button>
      </footer>
    </>
  );
}
