// Regenerate the data with thesis/scripts/update_overview_tables.py.
#import "benchmark-table.typ": format-percent, split-name, split-phrase
#let data = json("assets/overview_metrics.json")
#let metrics = ("MRR", "Recall@5")

#let interval-text(interval) = {
  let lower = format-percent(interval.ci_lower)
  let upper = format-percent(interval.ci_upper)
  "[" + lower + ", " + upper + "]"
}

#let display-score(value, maximum) = {
  let formatted = format-percent(value)
  if value == maximum { strong(formatted) } else { formatted }
}

#let absolute-test-table(dataset) = {
  let run = data.test.find(run => run.dataset == dataset)
  let maxima = metrics.map(metric => {
    let scores = run.algorithms.map(algorithm => algorithm.metrics.at(metric))
    (
      weighted: calc.max(..scores.map(score => score.weighted.estimate)),
      unweighted: calc.max(..scores.map(score => score.unweighted)),
    )
  })
  figure(
    {
      set text(size: 9pt)
      table(
        columns: (1.65fr, 1fr, 1fr, 1fr, 1fr),
        align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
        inset: (x: 4pt, y: 2pt),
        stroke: 0.4pt + luma(80%),
        table.header(
          table.cell(rowspan: 2)[*Algorithm*],
          table.cell(colspan: 2)[*MRR*],
          table.cell(colspan: 2)[*Recall\@5*],
          [Weighted], [Unweighted], [Weighted], [Unweighted],
        ),
        ..run.algorithms.map(algorithm => (
          [#algorithm.label #if algorithm.detail != "" [\ #text(size: 8pt, algorithm.detail)]],
          ..metrics.enumerate().map(((index, metric)) => {
            let scores = algorithm.metrics.at(metric)
            let weighted = scores.weighted
            let maximum = maxima.at(index)
            (
              [#display-score(weighted.estimate, maximum.weighted) \ #text(size: 8pt, interval-text(weighted))],
              display-score(scores.unweighted, maximum.unweighted),
            )
          }).flatten(),
        )).flatten(),
      )
    },
    kind: table,
    caption: [Absolute scores on the #run.label #split-name(run.split) split, as percentages.],
  )
}

#let aggregation-sensitivity-table(run) = {
  let methods = ("math_hash", "vishash").map(id =>
    run.algorithms.position(algorithm => algorithm.id == id)
  )
  let mean(values) = values.fold(0.0, (total, value) => total + value) / values.len()
  let rows = (false, true).map(include-inversion => {
    let transformations = run.rows.filter(row =>
      row.transformation != "original" and (include-inversion or row.transformation != "full_colour_inversion")
    )
    let families = transformations.map(row => row.category).dedup().map(category =>
      transformations.filter(row => row.category == category)
    )
    (false, true).map(equal-families => {
      let scores = metrics.map(metric => {
        let values = methods.map(index => {
          let average(rows) = mean(rows.map(row => row.metrics.at(metric).at(index)))
          if equal-families { mean(families.map(average)) } else { average(transformations) }
        })
        let best = calc.max(..values)
        values.map(value => display-score(value, best))
      }).flatten()
      (
        if include-inversion { [Included] } else { [Excluded] },
        if equal-families { [Equal per family] } else { [Equal per transformation] },
        ..scores,
      )
    }).flatten()
  }).flatten()
  figure(
    {
      set text(size: 9pt)
      table(
        columns: (1.15fr, 2.3fr, 1fr, 1fr, 1fr, 1fr),
        align: (x, y) => if x < 2 { left + horizon } else { center + horizon },
        inset: (x: 4pt, y: 4pt),
        stroke: 0.4pt + luma(80%),
        table.header(
          table.cell(rowspan: 2)[*Full-colour inversion*],
          table.cell(rowspan: 2)[*Weighting*],
          table.cell(colspan: 2)[*MRR*],
          table.cell(colspan: 2)[*Recall\@5*],
          ..([MathHash], [VisHash]) * 2,
        ),
        ..rows,
      )
    },
    kind: table,
    caption: [Sensitivity of photograph test scores to transformation weighting and the inclusion of full colour inversion. Scores are percentages. The unchanged `original` transformation is excluded.],
  )
}

#let ablation-table(runs, mark-zero: false) = figure(
  {
    set text(size: 8pt)
    let maxima = runs.map(run => metrics.map(metric =>
      calc.max(..run.variants.map(variant => variant.metrics.at(metric).score))
    ))
    let cell(result, maximum) = [
      #display-score(result.score, maximum)
      #if result.difference != none [
        \ #format-percent(result.difference.estimate, signed: true)#if mark-zero and result.difference.ci_lower <= 0 and result.difference.ci_upper >= 0 [†]
        \ #text(size: 7pt, interval-text(result.difference))
      ]
    ]
    table(
      columns: (3.7cm,) + (1fr,) * 6,
      align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
      inset: (x: 2pt, y: 2pt),
      stroke: 0.4pt + luma(80%),
      table.header(
        table.cell(rowspan: 2)[*Configuration*],
        ..runs.map(run => table.cell(colspan: 2, strong(run.label))),
        ..([MRR], [Recall\@5]) * runs.len(),
      ),
      ..runs.first().variants.enumerate().map(((index, variant)) => (
        [#variant.label],
        ..runs.zip(maxima).map(((run, maximum)) =>
          metrics.zip(maximum).map(((metric, best)) => cell(run.variants.at(index).metrics.at(metric), best))
        ).flatten(),
      )).flatten(),
    )
  },
  kind: table,
  caption: [MathHash ablations on #split-phrase(runs). Cells contain score, then the reference score minus the variant, using the weighted variants of the metrics. The reference is unaligned MathHash without extraction blur.#if mark-zero [ † Not significant: the 95% bootstrap interval includes zero.]],
)

#let validation-ablation-table(mark-zero: false) = ablation-table(data.ablations, mark-zero: mark-zero)
#let test-ablation-table(mark-zero: false) = ablation-table(data.test_ablations, mark-zero: mark-zero)

#let pdq-category-table() = figure(
  table(
    columns: (1.65fr, 1fr, 1fr, 1fr, 1fr),
    align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
    inset: (x: 4pt, y: 3pt),
    stroke: 0.4pt + luma(80%),
    table.header(
      table.cell(rowspan: 2)[*PDQ variant*],
      table.cell(colspan: 2)[*Geometric*],
      table.cell(colspan: 2)[*Photometric*],
      [MRR], [Recall\@5], [MRR], [Recall\@5],
    ),
    ..data.pdq_categories.variants.map(variant => (
      [#variant.label],
      ..("Geometric", "Photometric").map(category =>
        metrics.map(metric => format-percent(variant.categories.at(category).at(metric)))
      ).flatten(),
    )).flatten(),
  ),
  caption: [PDQ scores on the maths #split-name(data.pdq_categories.split) split, shown as percentages. Full colour inversion is excluded from the photometric category.],
)
