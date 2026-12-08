#import "../contents/results/summary-tables.typ": pairwise-data
#import "../contents/results/benchmark-table.typ": format-percent, split-name

#let results-comparison(primary-dark, dataset: "math", metric: "MRR") = [
#let run = pairwise-data.runs.find(run => run.dataset == dataset)
// Retain the thesis ordering and pairwise intervals for the six base methods.
#let selected = ("math_hash", "vishash", "pdq", "phash", "dhash", "ahash")
#let indices = range(run.algorithms.len()).filter(i => run.algorithms.at(i).id in selected)
#let comparison(i, j) = run.metrics.at(metric).at(i).at(j - i - 1)
#let not-significant(c) = c.ci_lower <= 0 and c.ci_upper >= 0
#let any-marked = indices.enumerate().any(((row, i)) =>
  indices.slice(row + 1).any(j => not-significant(comparison(i, j))))
#let dataset-label = if dataset == "math" { [Mathematical figures] } else { [Photographs] }
#text(size: 16pt, weight: "bold")[#dataset-label: difference in weighted #metric]
#v(5pt)
#text(size: 11pt, fill: luma(40%))[Difference between the method on the left and the method at the top, in percentage points, on the #split-name(run.split) split]
#v(10pt)
#table(
  columns: (1.35fr, 1.15fr, 1fr, 1fr, 1fr, 1fr, 1fr),
  align: center + horizon,
  inset: (x: 3pt, y: 8pt),
  stroke: 2pt + white,
  table.cell(fill: white)[],
  ..indices.map(i => table.cell(
    fill: if run.algorithms.at(i).id == "math_hash" { primary-dark } else { luma(25%) },
    text(size: 11pt, fill: white, weight: "bold", run.algorithms.at(i).label),
  )),
  ..indices.enumerate().map(((row, i)) => (
    table.cell(
      fill: if run.algorithms.at(i).id == "math_hash" { primary-dark } else { luma(25%) },
      align: left + horizon,
      text(size: 11pt, fill: white, weight: "bold", run.algorithms.at(i).label),
    ),
    ..indices.enumerate().map(((column, j)) => {
      if column <= row {
        table.cell(fill: luma(96%))[]
      } else {
        let pair = comparison(i, j)
        let marked = not-significant(pair)
        let mathhash = run.algorithms.at(i).id == "math_hash" or run.algorithms.at(j).id == "math_hash"
        table.cell(fill: if marked { luma(94%) } else if mathhash { rgb("#f8dddd") } else { rgb("#e8eef3") })[
          #text(size: 13pt, weight: "bold", fill: if marked { luma(45%) } else if mathhash { primary-dark } else { rgb("#253c50") })[
            #format-percent(pair.estimate, signed: true)#if marked [#sym.dagger]
          ]
        ]
      }
    }),
  )).flatten(),
)
#if any-marked [
  #v(8pt)
  #text(size: 10pt, fill: luma(35%))[#sym.dagger Not significant: the 95% bootstrap interval includes zero.]
]
]
