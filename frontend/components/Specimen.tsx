/** A page of Darwin (1859, public domain) being marked: shows what the product does before any upload. */
const LINES: [string, boolean][] = [
  ["to the whole animal and vegetable kingdoms.", false],
  ["As many more individuals of each species are", true],
  ["born than can possibly survive; and as, conse-", true],
  ["quently, there is a frequently recurring struggle", true],
  ["for existence, it follows that any being, if it", true],
  ["vary however slightly in any manner profitable", false],
  ["to itself, under the complex and sometimes", false],
  ["varying conditions of life, will have a better", false],
  ["chance of surviving, and thus be naturally", false],
];

export function Specimen({ className = "" }: { className?: string }) {
  let n = 0;
  return (
    <figure className={className}>
      <div className="sheet sheet-in px-[9%] py-[8%] text-[#1a1a17]" aria-hidden>
        <div className="mb-[5%] flex justify-between font-serif text-[0.8em] text-[#55554d]">
          <span>Introduction.</span>
          <span>5</span>
        </div>
        <div className="font-serif leading-[1.75]">
          {LINES.map(([text, marked]) => (
            <span key={text} className="specimen-line">
              {marked && <span className="ink" style={{ "--delay": `${700 + n++ * 380}ms` } as React.CSSProperties} />}
              {text}
            </span>
          ))}
        </div>
      </div>
      <figcaption className="mt-5 text-sm text-desk-muted">
        Charles Darwin, <cite>On the Origin of Species</cite>, 1859, page 5
      </figcaption>
    </figure>
  );
}
