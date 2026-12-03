#import "radboud-thesis.typ": radboud-thesis, appendix

#show: radboud-thesis.with(
  title: "Perceptual hashing for mathematical figures: Algorithm design and evaluation method",
  subtitle: "",
  authors: ((
    name: "Josja Koopmans",
    student-number: "s1071047",
  ),),
  supervisors: (("Supervisor", "prof. dr. ir. A.P. de Vries (Arjen)"), ("Second reader", "prof. dr. ir. D. Hiemstra (Djoerd)")),
  abstract: [We introduce a new method, MathHash, that is specifically tuned for perceptual hashing of mathematical figures. In addition, we create a method for evaluating perceptual hashing algorithms on a wide range of transformations and types of images, and we introduce a new dataset of mathematical figures. We evaluate our method against existing perceptual hashing algorithms and find that it has a higher weighted MRR than the evaluated baselines on mathematical figures (97.11% vs 94.75% for the best baseline, VisHash) and patent drawings (97.58% vs 94.17%), while performing comparably on photographs (98.76% vs 99.67% for VisHash). However, hard-negative tests show that it struggles to distinguish figures that differ only in their axis labels.],
  thesis-type: "Master's Thesis",
  study: "Computing Science",
  date: datetime.today(),
  show_chapter: false,
)

#{
  set par(leading: 0.45em)
  show outline.entry.where(level: 1): set block(above: 0.95em)
  outline()
}

#pagebreak()

#counter(page).update(1)
#set page(numbering: "1")

#include "contents/_index.typ"

#pagebreak(weak: true)
#bibliography("bibliography.bib", style: "association-for-computing-machinery")

#show: appendix

#pagebreak(weak: true)
#include "contents/appendices/additional-comparisons.typ"

#pagebreak(weak: true)
#include "contents/appendices/test-results.typ"
