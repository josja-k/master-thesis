#import "../results/benchmark-table.typ": benchmark-table, rank-metrics, split-phrase
#let catalog = json("../results/assets/transformation_metrics.json")

= Per-transformation test results <raw-test-results>

#let runs = catalog.runs.values().filter(data => data.split in ("test", "test_alt"))
Each table reports one metric for every transformation on one dataset, using #split-phrase(runs). Scores are percentages, and mean and median first-match ranks are given as positions in the reference set. Category markers use both shape and colour. VisHash uses scaled Euclidean distance, so its normalized Hamming distance is shown as N/A.

#let lower-is-better = rank-metrics + ("mean normalized Hamming distance",)
#let entries = ()
#for data in runs {
  for metric in data.metrics {
    entries.push((data: data, metric: metric))
  }
}
#for (index, entry) in entries.enumerate() {
  if index > 0 and index != entries.len() - 1 {
    { pagebreak() }
  }
  let table-label = label("raw-" + entry.data.dataset + "-" + entry.data.split.replace("_", "-") + "-" + lower(entry.metric).replace(regex("[^a-z0-9]+"), "-"))
  [
    #benchmark-table(
      entry.data,
      metric: entry.metric,
      higher-is-better: entry.metric not in lower-is-better,
    )#table-label
  ]
}
