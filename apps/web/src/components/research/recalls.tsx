import Link from "next/link";
import { recallsText, type Recalls } from "@/lib/recalls";
import { readOn, safeLink } from "@/lib/rules";

/** What a search of the published recalls found for the kind of product a result is. */
export function RecallsFound({ found }: { found: Recalls }) {
  const page = safeLink(found.url);
  return (
    <div className="space-y-2">
      <p>{recallsText(found)}</p>
      {found.latest.length > 0 && (
        <ul className="space-y-1 text-sm" aria-label="The newest of them">
          {found.latest.map((item) => {
            const link = item.url ? safeLink(item.url) : null;
            return (
              <li key={item.number}>
                <span className="muted">{item.date ? readOn(item.date) : "No date"}: </span>
                {link ? (
                  <a href={link} target="_blank" rel="noreferrer noopener" className="underline">
                    {item.title}
                  </a>
                ) : (
                  item.title
                )}
              </li>
            );
          })}
        </ul>
      )}
      <p className="muted text-sm">
        The words were worked out from the product&apos;s name by rule, and other words for the same thing may
        find more or fewer. A recall is of one product, not of every product of its kind. Searched on{" "}
        {readOn(found.retrieved_on)} in{" "}
        {page ? (
          <a href={page} target="_blank" rel="noreferrer noopener" className="underline">
            {found.source}
          </a>
        ) : (
          found.source
        )}
        .{" "}
        <Link href="/product-checks" className="underline">
          Search with words of your own under Product checks
        </Link>
        .
      </p>
    </div>
  );
}
