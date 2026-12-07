// Reusable per-transformation table. Pass one exported run and a metric name.
#let rank-metrics = ("mean first-TP rank", "median first-TP rank")

// Dataset split names as they appear in the released data, e.g. `test_alt`.
#let split-name(split) = raw(split)

// Describe the splits behind a set of runs, e.g. "the `test_alt` split for maths and
// the `test` split for photographs and design patents".
#let split-phrase(runs) = {
  let name(run) = lower(run.at("label", default: run.at("dataset_name", default: run.dataset)))
  let splits = runs.map(run => run.split).dedup()
  if splits.len() == 1 [the #split-name(splits.first()) split#if runs.len() > 1 [s]] else {
    splits.map(split => [the #split-name(split) split for #runs.filter(run => run.split == split).map(name).join(", ", last: " and ")]).join(", ", last: " and ")
  }
}

#let format-score(value, signed: false, digits: 2) = {
  let rounded = calc.round(value, digits: digits)
  let parts = str(if rounded == 0 { 0 } else { rounded }).split(".")
  let sign = if signed and rounded > 0 { "+" } else { "" }
  let decimals = if digits > 0 {
    "." + (parts.at(1, default: "") + "0" * digits).slice(0, digits)
  } else { "" }
  sign + parts.first() + decimals
}

#let format-percent(value, signed: false, digits: 2) = format-score(value * 100, signed: signed, digits: digits)

#let category-styles = (
  "Geometric": (shape: "square", colour: rgb("#d1493f")),
  "Photometric": (shape: "star", colour: rgb("#f2c94c")),
  "Filtering and distortion": (shape: "triangle", colour: rgb("#3679bf")),
  "Resolution changes": (shape: "diamond", colour: rgb("#8954a8")),
  "Overlays": (shape: "circle", colour: rgb("#32865b")),
  "Original": (shape: "ring", colour: rgb("#666666")),
)

#let category-marker(category) = {
  assert(category in category-styles, message: "Unknown transformation category: " + category)
  let style = category-styles.at(category)
  let outline = 0.4pt + black
  let marker = if style.shape == "square" {
    rect(width: 6pt, height: 6pt, fill: style.colour, stroke: outline)
  } else if style.shape == "star" {
    polygon(
      ..range(10).map(i => {
        let angle = -90deg + i * 36deg
        let radius = if calc.rem(i, 2) == 0 { 4pt } else { 1.8pt }
        (4pt + radius * calc.cos(angle), 4pt + radius * calc.sin(angle))
      }),
      fill: style.colour, stroke: outline,
    )
  } else if style.shape == "triangle" {
    polygon((0pt, 7pt), (3.5pt, 0pt), (7pt, 7pt), fill: style.colour, stroke: outline)
  } else if style.shape == "diamond" {
    polygon((3.5pt, 0pt), (7pt, 3.5pt), (3.5pt, 7pt), (0pt, 3.5pt), fill: style.colour, stroke: outline)
  } else {
    circle(radius: 3pt, fill: if style.shape == "ring" { none } else { style.colour }, stroke: outline)
  }
  box(width: 10pt, height: 8pt, align(center + horizon, marker))
}

#let benchmark-table(
  data, metric: "MRR", digits: 2, higher-is-better: true, caption: auto,
  row-heading: [*Transformation*], row-label: row => row.transformation,
) = {
  assert(metric in data.metrics, message: "Metric not exported: " + metric)
  assert(type(digits) == int and digits >= 0 and digits <= 8, message: "digits must be an integer from 0 to 8")
  let present-categories = data.rows.map(row => row.at("category", default: none)).filter(it => it != none).dedup()
  let is-rank = metric in rank-metrics
  let metric-label = (
    "TPR@FPR=0.01": "TPR at 1% FPR",
    "TPR@FPR=0.001": "TPR at 0.1% FPR",
    "mean normalized Hamming distance": "Mean normalized Hamming distance",
  ).at(metric, default: metric)
  let table-caption = if caption == auto [
    #metric-label on the #data.dataset_name dataset, #split-name(data.split) split.
    #if not is-rank [Values are percentages.]
    #if higher-is-better [Higher] else [Lower] is better.
  ] else { caption }
  figure(
    {
      set text(size: 8pt)
      set par(justify: false)
      let values = data.rows.map(row => row.metrics.at(metric)).flatten().filter(value => value != none)
      let minimum = calc.min(..values)
      let maximum = calc.max(..values)
      let format-value(value) = if is-rank {
        format-score(value, digits: digits)
      } else {
        format-percent(value, digits: digits)
      }
      let groups = ()
      for algorithm in data.algorithms {
        if groups.len() == 0 or groups.last().last().label != algorithm.label {
          groups.push((algorithm,))
        } else {
          groups.last().push(algorithm)
        }
      }
      table(
        columns: (4.25cm,) + (1fr,) * data.algorithms.len(),
        inset: (x: 2pt, y: 1.5pt),
        align: (x, y) => if x == 0 { left } else { center },
        stroke: 0.4pt + luma(80%),
        table.header(
          table.cell(rowspan: 2, align: left + horizon, row-heading),
          ..groups.map(group => {
            let name = strong(group.first().label)
            if group.len() == 1 and group.first().detail == "" {
              table.cell(rowspan: 2, align: center + horizon, name)
            } else {
              table.cell(colspan: group.len(), name)
            }
          }),
          ..groups.filter(group => group.len() > 1 or group.first().detail != "").flatten().map(algorithm => {
            text(size: 6.5pt, if algorithm.detail == "" { [Base] } else {
              algorithm.detail.split(", ").map(part => [#part]).join(linebreak())
            })
          }),
        ),
        ..data.rows.map(row => {
          let scores = row.metrics.at(metric)
          let available = scores.filter(value => value != none)
          let best = if available.len() == 0 { none } else if higher-is-better {
            calc.max(..available)
          } else {
            calc.min(..available)
          }
          let category = row.at("category", default: none)
          let label = if category == none { [#row-label(row)] } else {
            [#category-marker(category)#h(2pt)#row-label(row)]
          }
          (label,) + scores.map(value => {
            if value == none {
              return table.cell(fill: luma(96%))[N/A]
            }
            // Match the viewer's global HSL scale across this table's cells.
            let score = if maximum == minimum { 0.5 } else { (value - minimum) / (maximum - minimum) }
            if not higher-is-better { score = 1 - score }
            table.cell(
              fill: color.hsl(140deg, 24%, (96 - score * 26) * 1%),
              text(weight: if calc.abs(value - best) < 1e-12 { "bold" } else { "regular" }, format-value(value)),
            )
          })
        }).flatten(),
      )
      if present-categories.len() > 0 {
        v(5pt)
        grid(
          columns: (1fr, 1fr, 1.5fr, 1.5fr, 1fr, 1fr),
          column-gutter: 4pt, row-gutter: 3pt,
          ..present-categories.map(category => [#category-marker(category)#h(2pt)#category]),
        )
      }
    },
    kind: table,
    caption: table-caption,
  )
}
