#import "radboud-thesis.typ": radboud-thesis, appendix

#show: radboud-thesis.with(
  title: "Perceptual hashing for mathematical figures: Algorithm design and evaluation method",
  subtitle: "",
  authors: ((
    name: "Josja Koopmans",
    student-number: "s1071047",
  ),),
  supervisors: (("Supervisor", "prof. dr. ir. A.P. de Vries (Arjen)"), ("Second reader", "prof. dr. ir. D. Hiemstra (Djoerd)")),
  abstract: [
    Perceptual hashing is used to efficiently find near-duplicates in a large collection of images. Mathematical figures are a difficult class, because they are sparse and small changes in the image often change the meaning of figures. We introduce a new method, MathHash, that is specifically tuned for perceptual hashing of mathematical figures. In addition, we create a method for evaluating perceptual hashing algorithms on a wide range of transformations and types of images, and we introduce a new dataset of mathematical figures. We evaluate our method against existing perceptual hashing algorithms and find that it outperforms the evaluated baselines on mathematical figures and patent drawings, while performing comparably on photographs. However, our synthetic hard-negative dataset shows that it struggles to distinguish figures that differ only in their axis labels.],
  thesis-type: "Master's Thesis",
  study: "Computing Science",
  date: datetime(year: 2026, month: 12, day: 7),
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
#include "contents/appendices/transformations.typ"

#pagebreak(weak: true)
#include "contents/appendices/additional-comparisons.typ"

#pagebreak(weak: true)
#include "contents/appendices/test-results.typ"
