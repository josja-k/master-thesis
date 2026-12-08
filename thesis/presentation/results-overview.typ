#import "../contents/results/overview-tables.typ": data
#import "../contents/results/benchmark-table.typ": format-percent, split-phrase

#let results-overview(primary-dark) = [
#let datasets = (
  ("math", [Mathematical figures]),
  ("patents", [Patent drawings]),
  ("flickr", [Photographs]),
)
#let methods = ("math_hash", "vishash", "pdq", "phash", "dhash", "ahash")
#let runs = datasets.map(((id, _)) => data.test.find(run => run.dataset == id))
#let algorithm(run, id) = run.algorithms.find(algorithm => algorithm.id == id)
#let score(run, id, metric) = algorithm(run, id).metrics.at(metric).weighted.estimate
#let best(run, metric) = calc.max(..methods.map(id => score(run, id, metric)))

#set par(justify: false)
#table(
  columns: (1.3fr, 1fr, 1fr, 1fr),
  align: center + horizon,
  inset: (x: 4pt, y: 9pt),
  stroke: 2pt + white,
  table.cell(fill: white)[],
  ..datasets.map(((_, label)) => table.cell(fill: luma(25%),
    text(size: 14pt, fill: white, weight: "bold", label))),
  ..methods.map(id => {
    let mathhash = id == "math_hash"
    (
      table.cell(
        fill: if mathhash { primary-dark } else { luma(25%) },
        align: left + horizon,
        text(size: 15pt, fill: white, weight: "bold", algorithm(runs.first(), id).label),
      ),
      ..runs.map(run => {
        let mrr = score(run, id, "MRR")
        let recall = score(run, id, "Recall@5")
        let top = mrr == best(run, "MRR")
        table.cell(fill: if top { rgb("#f8dddd") } else /*if mathhash { rgb("#080101") } else */{ luma(96%) })[
          #text(size: 18pt, weight: if top { "bold" } else { "regular" },
            fill: if top { primary-dark } else { black }, format-percent(mrr, digits: 1))
          #h(0.3em)
          #text(size: 11pt, fill: luma(40%), format-percent(recall, digits: 1))
        ]
      }),
    )
  }).flatten(),
)
#v(4pt)
#text(size: 10pt, fill: luma(35%))[
  Large numbers are weighted MRR, small numbers are weighted Recall\@5, both percentages. Evaluated on #split-phrase(runs). The best algorithm per dataset is highlighted. All differences between MathHash and VisHash are significant (95% CI excludes zero).
]
]
