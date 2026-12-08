#import "../contents/results/benchmark-table.typ": format-percent, split-name

// Look runs up by dataset: maths uses the test_alt split, the others the test split.
#let catalog = json("../contents/results/assets/transformation_metrics.json").runs.values()
#let run-for(dataset) = catalog.find(run => run.dataset == dataset)
// Colour inversion is left out of the main talk and shown on a backup slide.
#let focus = (
  ("10p_right_shift", [10% right shift]),
  ("vignette_0_7", [Vignette (0.7)]),
)
#let inversion = (("full_colour_inversion", [Full colour inversion]),)
#let datasets = (
  ("math", [Mathematical figures]),
  ("patents", [Patent drawings]),
  ("flickr", [Photographs]),
)

#let mrr(run, transformation, id) = {
  let index = run.algorithms.position(algorithm => algorithm.id == id)
  run.rows.find(row => row.transformation == transformation).metrics.MRR.at(index)
}
#let label(run, id) = run.algorithms.find(algorithm => algorithm.id == id).label

// Low scores are a soft rose, high scores fade to white.
#let shade = gradient.linear(rgb("#e79a9a"), rgb("#f4cccc"), rgb("#fcefef"), white)
#let heat-cell(value, size: 14pt, digits: 0) = {
  if value == none { return table.cell(fill: luma(96%))[--] }
  table.cell(fill: shade.sample(value * 100%), text(
    size: size, weight: "bold",
    format-percent(value, digits: digits),
  ))
}

#let header(body, mathhash: false) = table.cell(
  fill: if mathhash { rgb("#8e0000") } else { luma(25%) },
  text(size: 14pt, fill: white, weight: "bold", body),
)

#let note = text(size: 10pt, fill: luma(35%))[MRR in percent. Higher is better. Mathematical figures: #split-name(run-for("math").split) split; patents and photographs: #split-name(run-for("flickr").split) split.]

// Slide 2: all six methods on mathematical figures.
#let hardest-transformations(rows: focus) = {
  let run = run-for("math")
  let methods = ("math_hash", "vishash", "pdq", "phash", "dhash", "ahash")
  set par(justify: false)
  text(size: 15pt, weight: "bold")[MRR on mathematical figures]
  v(6pt)
  table(
    columns: (1.6fr,) + (1fr,) * methods.len(),
    align: center + horizon,
    inset: (x: 3pt, y: 14pt),
    stroke: 2pt + white,
    table.cell(fill: white)[],
    ..methods.map(id => header(label(run, id), mathhash: id == "math_hash")),
    ..rows.map(((transformation, name)) => (
      table.cell(fill: luma(25%), align: left + horizon, text(size: 15pt, fill: white, weight: "bold", name)),
      ..methods.map(id => heat-cell(mrr(run, transformation, id), size: 18pt)),
    )).flatten(),
  )
  v(4pt)
  note
}

// Slide 3: the same transformations on each image type.
#let per-image-type(rows: focus, digits: 0) = {
  let methods = ("math_hash", "vishash", "pdq")
  set par(justify: false)
  text(size: 15pt, weight: "bold")[MRR per image type]
  v(6pt)
  table(
    columns: (1.8fr,) + (1fr,) * (methods.len() * datasets.len()),
    align: center + horizon,
    inset: (x: 2pt, y: 14pt),
    stroke: 2pt + white,
    table.vline(x: 1, stroke: 10pt + white),
    table.vline(x: 1 + methods.len(), stroke: 14pt + white),
    table.vline(x: 1 + 2 * methods.len(), stroke: 14pt + white),
    table.cell(fill: white, rowspan: 2)[],
    ..datasets.map(((_, name)) => table.cell(colspan: methods.len(), fill: luma(15%),
      text(size: 14pt, fill: white, weight: "bold", name))),
    ..datasets.map(_ => methods.map(id => header(
      text(size: 11pt, label(run-for("math"), id)), mathhash: id == "math_hash",
    ))).flatten(),
    ..rows.map(((transformation, name)) => (
      table.cell(fill: luma(25%), align: left + horizon, text(size: 14pt, fill: white, weight: "bold", name)),
      ..datasets.map(((key, _)) => methods.map(id =>
        heat-cell(mrr(run-for(key), transformation, id), size: 16pt, digits: digits)
      )).flatten(),
    )).flatten(),
  )
  v(4pt)
  note
}
