import { retrieved, type Source } from "@/lib/sources";

/** Where an answer came from and when: shown under every looked-up result. */
export function SourceLine({ source, caveats }: { source: Source; caveats: string[] }) {
  return (
    <div className="muted space-y-1 text-sm">
      <p>
        Source:{" "}
        <a href={source.url} target="_blank" rel="noreferrer noopener" className="underline">
          {source.name}
        </a>{" "}
        · retrieved {retrieved(source)}
      </p>
      {caveats.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-5">
          {caveats.map((caveat) => (
            <li key={caveat}>{caveat}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
