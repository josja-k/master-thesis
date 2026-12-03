// Regenerate the snapshots with thesis/scripts/update_pdq_table.py,
// update_oracle_table.py, update_pairwise_table.py, and update_test_alt_comparison.py.
#import "benchmark-table.typ": format-percent, split-name, split-phrase
#import "overview-tables.typ": data as overview-data
#let pdq-data = json("assets/pdq_metrics.json")
#let oracle-data = json("assets/oracle_metrics.json")
#let pairwise-data = json("assets/pairwise_metrics.json")
#let test-alt-comparison-data = json("assets/test_alt_comparison.json")

#let pdq-table(datasets, caption, mark-zero: false) = figure(
  {
    set text(size: 9pt)
    let cell(values, signed: false) = if values == none { [] } else {
      let estimate = format-percent(values.estimate, signed: signed)
      let lower = format-percent(values.ci_lower, signed: signed)
      let upper = format-percent(values.ci_upper, signed: signed)
      [
        #estimate#if signed and mark-zero and values.ci_lower <= 0 and values.ci_upper >= 0 [†] \
        #text(size: 8pt, "[" + lower + ", " + upper + "]")
      ]
    }
    table(
      columns: (1.3fr, 1fr, 1fr, 1fr, 1fr),
      align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
      inset: (x: 4pt, y: 3pt),
      stroke: 0.4pt + luma(80%),
      table.header(
        table.cell(rowspan: 2)[*PDQ variant*],
        table.cell(colspan: 2)[*Weighted MRR*],
        table.cell(colspan: 2)[*Weighted Recall\@5*],
        [Score (%)], [Difference vs PDQ], [Score (%)], [Difference vs PDQ],
      ),
      ..pdq-data.runs.filter(run => run.dataset in datasets).map(run => (
        table.cell(colspan: 5, align: left, fill: luma(95%), strong(run.label)),
        ..run.variants.map(variant => {
          let mrr = variant.metrics.at("MRR")
          let recall = variant.metrics.at("Recall@5")
          (
            [#variant.label],
            cell(mrr.score), cell(mrr.difference, signed: true),
            cell(recall.score), cell(recall.difference, signed: true),
          )
        }).flatten(),
      )).flatten(),
    )
  },
  kind: table,
  caption: caption,
)

#let oracle-table(algorithms) = {
  let fixed-method = algorithms.find(algorithm => algorithm.id == oracle-data.rows.first().fixed_method)
  figure(
    table(
      columns: (auto, auto, 1fr, 1fr, 1fr, 1.5fr),
      align: (x, y) => if x < 2 { left } else { center },
      inset: (x: 6pt, y: 5pt),
      stroke: 0.4pt + luma(80%),
      table.header([*Selected by*], [*Metric*], [*Fixed (%)*], [*Oracle (%)*], [*Gain*], [*95% CI for gain*]),
      ..oracle-data.rows.map(row => (
        row.objective,
        row.metric,
        format-percent(row.fixed),
        format-percent(row.oracle),
        format-percent(row.gain, signed: true),
        [#format-percent(row.ci_lower) to #format-percent(row.ci_upper)],
      )).flatten(),
    ),
    caption: [Per-image oracle on #oracle-data.images source images pooled across #split-phrase(overview-data.test). Weighted scores are percentages. Gains and their pointwise 95% paired bootstrap intervals are in percentage points. The best fixed method for both objectives was #fixed-method.label, #fixed-method.detail.],
  )
}

#let oracle-dataset-table() = {
  let metrics = ("MRR", "Recall@5")
  let best-by-dataset = overview-data.test.map(run => (
    label: run.label,
    winners: metrics.map(metric => {
      let estimate(algorithm) = algorithm.metrics.at(metric).weighted.estimate
      let best = run.algorithms.sorted(key: estimate).last()
      (label: best.label, detail: best.detail, score: estimate(best))
    }),
  ))
  let fixed = metrics.enumerate().map(((index, _)) =>
    best-by-dataset.fold(0.0, (total, row) => total + row.winners.at(index).score)
      / best-by-dataset.len()
  )
  let oracle = metrics.map(metric =>
    oracle-data.rows.find(row => row.objective == metric and row.metric == metric).oracle
  )
  figure(
    {
      set text(size: 9pt)
      table(
        columns: (1.5fr, 1fr, 1fr),
        align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
        inset: (x: 4pt, y: 3pt),
        stroke: 0.4pt + luma(80%),
        table.header([*Comparison*], [*Weighted MRR*], [*Weighted Recall\@5*]),
        ..best-by-dataset.map(row => (
          row.label,
          ..row.winners.map(best => [
            #format-percent(best.score) \
            #text(size: 8pt, best.label + if best.detail == "" { "" } else { " (" + best.detail + ")" })
          ]),
        )).flatten(),
        [Mean of dataset-specific best],
        ..fixed.map(value => format-percent(value)),
        [Per-image oracle],
        ..oracle.map(value => format-percent(value)),
        [Oracle gain (pp)],
        ..oracle.zip(fixed).map(((upper, baseline)) => format-percent(upper - baseline, signed: true)),
      )
    },
    caption: [Per-image oracle compared with the best fixed method observed on each dataset, using #split-phrase(overview-data.test). Scores are percentages and gains are in percentage points. Each split contributes 600 source images.],
  )
}

#let pairwise-scale = calc.max(
  0.0001,
  ..pairwise-data.runs.map(run => run.metrics.values().flatten().map(cell => calc.abs(cell.estimate))).flatten(),
)

#let method-label(algorithm) = [
  #algorithm.label
  #if algorithm.detail != "" [\ #text(size: 7pt, algorithm.detail)]
]

#let pairwise-matrix(run, metric, column-label-width, scale: pairwise-scale) = {
  let count = run.algorithms.len()
  let rows = run.metrics.at(metric)
  set text(size: 8pt)
  set par(leading: 0.25em)
  table(
    columns: (3.3cm,) + (1fr,) * count,
    align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
    inset: (x: 1pt, y: 1pt),
    stroke: 0.35pt + luma(82%),
    ..range(count).map(index => {
      let algorithm = run.algorithms.at(index)
      let comparisons = rows.at(index).map(interval => {
        let amount = calc.abs(interval.estimate) / scale
        let hue = if interval.estimate >= 0 { 205deg } else { 355deg }
        let fill = color.hsl(hue, 48%, (99 - 32 * amount) * 1%)
        let includes-zero = interval.ci_lower <= 0 and interval.ci_upper >= 0
        table.cell(fill: fill)[
          #text(size: 7.5pt, weight: "bold")[#format-percent(interval.estimate, signed: true)#if includes-zero [†]] \
          #text(size: 7.5pt)[\[#format-percent(interval.ci_lower), \ #format-percent(interval.ci_upper)\]]
        ]
      })
      (method-label(algorithm),) + (table.cell(fill: luma(96%))[],) * (index + 1) + comparisons
    }).flatten(),
    table.footer(
      table.cell(stroke: none)[],
      ..run.algorithms.map(algorithm => table.cell(
        stroke: none,
        align: center + top,
        rotate(-90deg, reflow: true, box(width: column-label-width)[
          #set text(hyphenate: false)
          #method-label(algorithm)
        ]),
      )),
    ),
  )
}

#let hard-negative-pairwise-table(data, subgroup, caption) = {
  let metric = "Strict pairwise win rate"
  let scale = calc.max(0.0001, ..data.pairwise.values().map(run =>
    run.metrics.at(metric).flatten().map(cell => calc.abs(cell.estimate))
  ).flatten())
  figure(
    pairwise-matrix(data.pairwise.at(subgroup), metric, 60pt, scale: scale),
    kind: table,
    caption: caption,
  )
}

#let pairwise-table(dataset, column-label-width: auto) = {
  let run = pairwise-data.runs.find(run => run.dataset == dataset)
  let caption = [Pairwise differences on the #run.label #split-name(run.split) split.]
  if dataset == "math" {
    caption += [ Each cell shows the row score minus the column score, with its pointwise 95% paired bootstrap interval below. Both are in percentage points. $dagger$ indicates that the unrounded interval includes zero.]
  } else {
    caption += [ See @pairwise-math for the cell notation.]
  }
  figure(
    [
      #text(size: 9pt, weight: "bold")[Weighted MRR]
      #pairwise-matrix(run, "MRR", column-label-width)
      #v(3pt)
      #text(size: 9pt, weight: "bold")[Weighted Recall\@5]
      #pairwise-matrix(run, "Recall@5", column-label-width)
    ],
    kind: table,
    caption: caption,
  )
}

#let test-alt-comparison-table() = {
  let data = test-alt-comparison-data
  let metrics = ("MRR", "Recall@5")
  let difference(scores) = [
    #format-percent(scores.difference, signed: true) \
    #text(size: 8pt, "[" + format-percent(scores.difference_ci_lower, signed: true) + ", " + format-percent(scores.difference_ci_upper, signed: true) + "]")
  ]
  figure(
    {
      set text(size: 9pt)
      table(
        columns: (1.65fr, 0.9fr, 0.9fr, 1.2fr, 0.9fr, 0.9fr, 1.2fr),
        align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
        inset: (x: 4pt, y: 2pt),
        stroke: 0.4pt + luma(80%),
        table.header(
          table.cell(rowspan: 2)[*Algorithm*],
          table.cell(colspan: 3)[*Weighted MRR*],
          table.cell(colspan: 3)[*Weighted Recall\@5*],
          ..([Original], [`test_alt`], [Difference]) * 2,
        ),
        ..data.algorithms.map(algorithm => (
          [#algorithm.label #if algorithm.detail != "" [\ #text(size: 8pt, algorithm.detail)]],
          ..metrics.map(metric => {
            let scores = algorithm.metrics.at(metric)
            (format-percent(scores.original), format-percent(scores.test_alt), difference(scores))
          }).flatten(),
        )).flatten(),
      )
    },
    kind: table,
    caption: [Weighted scores on the original maths `test` split and the alternate `test_alt` split, as percentages. Differences are `test_alt` minus original, in percentage points. Brackets show pointwise 95% bootstrap intervals for the difference.],
  )
}
