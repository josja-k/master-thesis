#import "benchmark-table.typ": benchmark-table, split-name, split-phrase
#import "summary-tables.typ": pdq-data, pdq-table, oracle-table, oracle-dataset-table, pairwise-table, hard-negative-pairwise-table, test-alt-comparison-table
#import "overview-tables.typ": absolute-test-table, aggregation-sensitivity-table, validation-ablation-table, test-ablation-table, pdq-category-table

// Regenerate with thesis/scripts/update_results_table.py; see thesis/scripts/
#let catalog = json("assets/transformation_metrics.json")

= Results <results>

We evaluated the six perceptual hashing algorithm families, 11 individual configurations, on the three datasets we constructed, across the 37 transformations we defined. We report the results in terms of the metrics we defined in the evaluation methodology section.

== Overall performance

We start by looking at the aggregate performance of the different algorithms we evaluated. @absolute-test-math, @absolute-test-flickr, and @absolute-test-patents contain the absolute scores of the different algorithms on the test sets. Note that the unweighted scores include full colour inversion and the unchanged baseline (`original`), while the weighted scores exclude these (see @full-colour-inversion). The brackets show pointwise 95% source-image bootstrap intervals. The best algorithm in each column is bolded.

We can see here (@absolute-test-math) that MathHash (432 bit, no extraction blur, the base variant), scoring a 97.11% weighted MRR and a weighted Recall\@5 of 98.31% on the maths test set, outperforms all other non-MathHash algorithms on mathematical figures. Among the non-MathHash algorithms, VisHash leads in weighted MRR (94.75%) and pHash leads in weighted Recall\@5 (96.43%).

#absolute-test-table("math") <absolute-test-math>

On the photographs dataset (@absolute-test-flickr), VisHash, scoring a 99.67% weighted MRR and a weighted Recall\@5 of 99.81%, outperforms all other algorithms. MathHash (432 bit, no extraction blur) scores a 98.76% weighted MRR with a 99.19% weighted Recall\@5. While this margin is statistically significant (see @pairwise-flickr), the difference is less than 1 percentage point in both metrics.

#absolute-test-table("flickr") <absolute-test-flickr>

On the patent images dataset (@absolute-test-patents), MathHash (432 bit, no extraction blur) scores a 97.58% weighted MRR and a weighted Recall\@5 of 98.92%, outperforming all other algorithms. The next best non-MathHash algorithm is VisHash, which scores a 94.17% weighted MRR and a weighted Recall\@5 of 95.50%.

#absolute-test-table("patents") <absolute-test-patents>

@pairwise-math shows the pairwise differences in the weighted MRR and Recall\@5 of the different algorithms, to determine whether these differences are statistically significant. Here, we conclude that all variants of MathHash perform statistically significantly better in both metrics than all non-MathHash algorithms.

For the additional comparisons between the different algorithms, @additional-test-comparisons contains the results for the other datasets. The differences between the base and best variants of MathHash and the best non-MathHash algorithm are statistically significant on all datasets, regardless of whether MathHash or the other algorithms perform better.

#pairwise-table("math", column-label-width: 60pt) <pairwise-math>

== Sensitivity to transformation weighting and inclusion

The weighted and unweighted scores we report throughout our results section differ in both how the different transformations are weighted, and in which transformations are included. To see how these parts affect the performance separately, we evaluate the performance of the base MathHash and VisHash algorithms on the photograph test set under four different combinations: including or excluding full colour inversion, and giving equal weight to each transformation or to each transformation family. The results are shown in @aggregation-sensitivity.

#aggregation-sensitivity-table(catalog.runs.flickr_test) <aggregation-sensitivity>

When full colour inversion is excluded, VisHash performs best on both metrics under both weighting schemes. Including full colour inversion reverses the ordering under both weightings. Giving equal weight to each transformation family narrows the gap between the methods in both cases. In this comparison, the inclusion of a single transformation changes which method leads, so how useful the aggregate scores are depends on whether that transformation matters for the intended application (see @full-colour-inversion).

== Transformation-specific performance

#let mrr-data = catalog.runs.at(catalog.primary)

@transformation-mrr shows the MRR of each algorithm as a percentage for each of the #mrr-data.transformation_count transformations on the #mrr-data.dataset_name dataset, using the #split-name(mrr-data.split) split.

Although our method (MathHash), in terms of weighted average MRR on the #split-name(mrr-data.split) split of the #mrr-data.dataset_name dataset, outperforms the other algorithms, it is not the best-performing algorithm for most individual transformations. However, the performance of all variants of MathHash is more consistent across the transformations than that of the other algorithms.

It should be noted that, everywhere where we report a confidence interval of the weighted averages, our method for calculating this score has some limitations. See @limitations for a discussion of these limitations.

Full per-transformation MRR and Recall\@5 tables for all test sets are provided in @raw-test-results. 

#benchmark-table(mrr-data, metric: "MRR") <transformation-mrr>

=== Full colour inversion transformation <full-colour-inversion>

Full colour inversion has some of the lowest MRR scores across all transformations. For every non-MathHash configuration, including VisHash, the MRR on the maths dataset is at most 0.23%. Most of these configurations score exactly 0.17% ($1/600$), which means that the original image is ranked last among the 600 reference images for every query. Among the binary methods, aHash, pHash, plain PDQ, and PDQ with VisHash cropping produce hashes that are nearly bitwise inverses of the original hashes, with mean normalized Hamming distances above 96%. The normalized Hamming distance is 79.88% for dHash and 78.05% for PDQ with MathHash alignment (see @raw-math-test-alt-mean-normalized-hamming-distance). These values are all much higher than those of every other transformation.

The 432-bit MathHash without extraction blur still reaches 81.69% MRR on the maths test set. The structure part of the hash, which finds the edges in the image, is rather stable for the original and colour-inverted images, and thus this part of the hash of the colour-inverted image is still very similar to the hash of the original image.

As specified in the benchmark protocol (see @transformations), full colour inversion is excluded from the weighted scores.

=== 10% right shift transformation

Another notable result is that of the 10% right shift transformation. This most clearly shows where the alignment step in our method is beneficial. The 10% right shift transformation is a translation, and thus the alignment step is able to align the transformed image with the original image, which allows the hash of the transformed image to be more similar to the hash of the original image. With extraction blur enabled in both 432-bit variants, MRR on maths rises from 71.90% for unaligned MathHash to 94.61% for aligned MathHash (@transformation-mrr).

It is notable that the non-aligned variants of MathHash still perform better than the other non-aligned algorithms (aHash, dHash, pHash, and plain PDQ) on maths MRR, while VisHash (which has an alignment step) scores higher. We hypothesize that this is because of the AROP features we use, specifically the radial and angular bins. A horizontal shift can move a vertical line fully into a different column of an axis-aligned grid. With AROP's radial and angular bins, shaped like a dartboard, part of the line may stay in the same bin after the shift.


== Ablation study <ablation-study>
We carried out an ablation study to evaluate the effect of the different components of our method. While running this study, we found that some of the components that we had included in our method actually reduced performance, and we adjusted our method accordingly. We describe these findings here.

=== Alignment step <ablation-alignment-step>

We first observed that the alignment step should be removed in an ablation inadvertently run on the mathematics test set. We subsequently ran it on the validation set, which confirmed the finding, but the design decision was partly informed by the test result. So, the test set is no longer fully independent. Because of this mistake, we created a new split for this dataset, the `test_alt` split. See @alternate-test-set.

If we look at the performance on the different transformations, we can see that the alignment step was beneficial on some geometric transformations, but reduced performance on several photometric transformations. We hypothesize that this is because a small change in the image (where a point in the image does or does not count as foreground) can lead to a large change in the alignment. A large change in the alignment will lead to a large change in the hash, which will reduce the similarity between the original and transformed images. This is especially true for the photometric transformations, where the alignment step is not necessary, and thus any change in the alignment is likely to be harmful.

This alignment step is included as one of the ablation study experiments ("Add foreground alignment"). The method in the ablation study does not use the extraction blur step we describe in the next subsection. We included the initial version of it, with the blur step, as a variation of MathHash in the main benchmarking.

=== Extraction blur <blur-step>

After we reran the ablation study, on the validation set, we found that another step we had included, an extraction blur step, also reduced performance on all three datasets. We adjusted the base algorithm accordingly. Its effect differs between the books in the maths test splits (see @ablation-differences).

Take this image (@boxplot-contrast-example) from the maths validation set, for example.
#figure(
  image("assets/image_00858-original-example.png", width: 63%),
  caption: [`image_00858.png` from the maths validation set. Reproduced with a border from #link("https://stephendavies.org/crystal2.pdf#page=25")[_The Crystal Ball Instruction Manual, Volume Two: Foundations for Data Science_], version 1.5, p. 19. © 2026 Stephen Davies and Evan Coleman, #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0].],
) <boxplot-contrast-example>

In @boxplot-detail-masks, we can see that, if we apply extraction blur, the detail mask loses a significant amount of information in the image, while this is included in the version without it. This leaves more information available to match the original image when extraction blur is omitted.

For this source image, MRR across the 37 transformations, including full colour inversion, was 75.26% with extraction blur and 86.82% without it. This shows that, for this image, the blur step is harmful to the performance of the algorithm.

#figure(
  image("assets/image_00858-original-details-masks.png", width: 63%),
  caption: [MathHash detail masks derived from @boxplot-contrast-example, under #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0]. The left mask uses extraction blur, and the right mask omits it.],
) <boxplot-detail-masks>

=== Ablation results

@validation-ablations shows how each component affects performance on the validation sets.

In these results, we can see that the effect of component filtering was small and dataset-dependent. Removing filtering slightly improved performance on weighted MRR for photographs, while the maths and patent MRR intervals include zero. While the results do not establish that component filtering is necessary, we decided to keep it as the performance difference is so minimal.

It is notable here that we can see how the algorithm performs differently on different datasets, as this lets us see which components are beneficial for which types of images. This could be used to create a more specialized variant of the algorithm for a specific type of image, which could be explored in future work (see @future-work-cah).

#validation-ablation-table() <validation-ablations>

At a fixed 216-bit budget, combining structure and detail outperforms either branch alone, supporting the idea that these components are complementary.

=== Test set ablation

After freezing the method, we also ran the same ablation on the test sets (@test-ablations). We did not use these results for changing our method, only for reporting here.

Most results agree with those on the validation set. The combined detail and structure elements still outperform both components on their own, on all three datasets, and adding foreground alignment or removing tensor smoothing still reduces performance on all three datasets. The 0.75 AROP power has a small but significant positive effect on all three datasets, rather than only on the photographs dataset. The one component that behaves differently is extraction blur: it still reduces performance on patents, but its effects on the maths and photographs datasets are no longer significant.

#test-ablation-table() <test-ablations>

== Alternate test set comparison <alternate-test-set>

We ran our benchmarks on both the original test split, and the alternate test split. This way, we can compare the performance on these test splits, for an indication of whether the performance characteristics we found on our test split hold on the alternate test split. Note that the design of the MathHash algorithm might have been slightly influenced by results measured on our original test split. See @ablation-alignment-step.

All results shown elsewhere in this thesis on the mathematics test set, except those that specifically say they are on the old, potentially contaminated set, are from the alternate test set. This only applies to the mathematics dataset; the test splits of the other two datasets were never contaminated. `test_alt` was built after freezing the algorithm, and thus the design of the algorithm was not influenced by its performance on this dataset. We only ran the benchmark on this split once, and made no changes to the algorithm afterwards.

=== Overall comparison

MathHash leads consistently across both splits (@test-alt-comparison). Base MathHash scores 97.54% on the original split, and 97.11% on `test_alt`, a difference that is not significant. The other MathHash variants do drop significantly: extraction blur scores drop by $1.51$ percentage points, aligned by $1.25$, and the 256-bit version by $0.64$. Most non-MathHash algorithms stay level or improve. Both aligned versions of PDQ drop significantly. This causes the gap between the base MathHash version and the best non-MathHash algorithm (VisHash) to shrink from $3.35$ to $2.36$ percentage points. MathHash still has a statistically significant lead. 

#test-alt-comparison-table() <test-alt-comparison>

The original split contained 6 books, three of which together contributed roughly 80% of the images. The alternate test set sources images from 14 different books. 

If running the ablation study on the original split had caused unfairly improved results through the design decisions it informed, the configuration chosen based on those results (base MathHash) should drop the most. Instead, we see that base MathHash drops the least of all four MathHash variants, and its change in performance is not significant. The other MathHash variants dropped more. This points to a difference in the images between the splits (which makes sense, since they come from different source books and were collected separately), rather than overfitting to the original split. Note that our results cannot prove this conclusion.

=== Ablation differences <ablation-differences>

In this paragraph, as in the ablation tables, differences are the reference score minus the variant score, so negative values mean that the variant performs better. In the contaminated test split, in our ablation study, extraction blur performed better than the non-extraction-blur version. The DCT encoding also performs better on the maths dataset than Haar, with a weighted MRR difference of $-0.36$ percentage points (95% CI of $[-0.57, -0.14]$). For `test_alt`, neither is significantly different (extraction blur +0.34 percentage points, 95% CI [-0.05, 0.76], DCT +0.01 percentage points, 95% CI [-0.27, 0.28]). This performance change did not hold across new books.

The effect of extraction blur depends on the book. Here, positive values mean that blur improves weighted MRR. On `test_alt`, blur improves weighted MRR on the algebra books ($+2.67$ percentage points on _Intermediate Algebra 2e_ and $+1.15$ on _Prealgebra 2e_), but reduces it on the statistics books ($-2.67$ percentage points on _Random_, $-1.81$ on _Learning Statistics with Python_, and $-1.34$ on _Learning Statistics with R_). These effects roughly cancel each other out, so the overall difference in performance with and without extraction blur is not significant. About half of the original test split came from _Precalculus: An Investigation of Functions_ and _Algebra and Trigonometry_, two books on which blur also improves weighted MRR ($+1.79$ and $+0.99$ percentage points respectively). This explains why extraction blur appeared to be better on the original split. Note that these are per-book means of per-image differences, without confidence intervals. Together with the fact that our original test set was built from fewer books, this suggests that our previous test set was not sufficiently representative of the larger set of books.

=== Thin lines under erosion <thin-line-erosion>

For MathHash, the transformation that changed the most when comparing the `test` and `test_alt` splits is the 1-pixel line erosion. MathHash scored a 92.61% MRR on the original test split, and 81.31% on the alternate. PDQ still gets 99.20% on `test_alt`.

Most of the difference in performance here comes from just one book, _Euclidean Plane and Its Relatives_, which supplied 79 images to the set. The figures in this book have very thin lines, around 1 pixel wide. MathHash's MRR on the erosion transform for that book is just 25.7%, while every other book in `test_alt` gets between 75.1% and 100% on the same test. As can be seen in @thin-line-erosion-example, the erosion removes nearly all the lines in the figure, only leaving part of the labels. MathHash is not able to handle this, while PDQ ranks every image from this book correctly (100% MRR). VisHash reaches 77.8%.

#figure(
  image("assets/alt_00012-line_erosion_1px-example.png", width: 90%),
  caption: [`alt_00012.png` from the maths `test_alt` split (left) and its 1-pixel line erosion (right). Reproduced with a border from #link("https://math.libretexts.org/Bookshelves/Geometry/Euclidean_Plane_and_its_Relatives_(Petrunin)/16%3A_Spherical_geometry/16.05%3A_Section_5-")[_Euclidean Plane and Its Relatives_]. © Anton Petrunin, #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0]. The eroded version is also under #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0].],
) <thin-line-erosion-example>

This shows that the performance of this algorithm can depend on the exact source input. If your inputs follow a consistent format, rather than general mathematical figures, it would be worth evaluating the algorithms on the exact kinds of data you intend to run the algorithm on.

== Content-adaptive hashing

The ablation study showed that both the source data (see @alternate-test-set) and the transformation applied to the image (see the alignment step) have an effect on the performance of the different algorithms. However, the difference in performance for different transformations is much larger than the difference in performance for different source data.

This leads us to ask whether it is possible to predict which algorithm will perform best on a given image (see @content-adaptive-hashing for the setup).

We found that, while the increase in performance for this perfect oracle is statistically significant, it is also rather small. This means that, while it is theoretically possible to improve performance by selecting the best algorithm for each image, in practice this gain may be difficult to exploit, as errors in the prediction could nullify it. 

#oracle-table(mrr-data.algorithms) <per-image-oracle>

#oracle-dataset-table() <per-dataset-fixed-oracle>

Relative to using the best fixed algorithm across all three datasets, the per-image oracle improves weighted MRR by 1.36 percentage points and weighted Recall\@5 by 0.84 percentage points when it is optimized for the respective metric (@per-image-oracle). Relative to using the best fixed algorithm for each dataset, these gains are 1.05 and 0.58 percentage points (@per-dataset-fixed-oracle). How much a real selector could actually recover remains an open question (discussed further in @future-work-cah).

== Aligned PDQ variants

PDQ's strong performance on photometric transformations, and weak performance on geometric transformations, motivated testing the two new aligned variants in @aligned-pdq. The results, on the maths test set, align with our earlier observations that the alignment step hurts performance on some (especially the photometric) transformations, and helps on others (especially the geometric transformations where no content is lost), shown in @pdq-category-scores.

#pdq-category-table() <pdq-category-scores>

PDQ with VisHash cropping improved both weighted metrics on photographs and patents, with paired confidence intervals above zero for all four differences from plain PDQ (@pdq-variant-comparison). PDQ with MathHash alignment improved both metrics on patents and reduced both on photographs. On maths images, both variants reduced both weighted metrics, with paired confidence intervals below zero for all four differences from plain PDQ.

These aggregate results partially hide important differences in the performance of the different variants on the different transformations. For example, on the maths test set (@transformation-mrr), unaligned PDQ reaches 99.20% MRR on 1-pixel line erosion. The aligned variants both perform worse on this transformation (72.93% for MathHash alignment and 88.58% for VisHash crop). On the 10% right shift transformation, unaligned PDQ reaches 0.18% MRR, while the aligned variants perform much better (48.23% for MathHash alignment and 55.25% for VisHash crop).

This shows that this alignment step is not universally beneficial, and that whether this step is beneficial depends on the image content and the transformations applied to it.

#pdq-table(("math", "flickr", "patents"), [Weighted PDQ scores on #split-phrase(pdq-data.runs). Scores are percentages and differences from plain PDQ are in percentage points. Brackets show pointwise 95% bootstrap intervals.]) <pdq-variant-comparison>

== Hard-negative dataset <hard-negative-results>
// Regenerate with thesis/scripts/update_hard_negative_table.py.
#let hard-negative-data = json("assets/hard_negative_metrics.json")

If we look at the results on our hard-negative dataset (@hard-negative-pairwise-all), we can see that, on average, PDQ performs better than MathHash. If we look further into the results on the individual image modifications (@hard-negative-scores), we can see that this is largely due to the axis-label edits.

If we exclude these edits (@hard-negative-pairwise-no-axis-labels), we can see that MathHash with extraction blur performs better than PDQ on average (+1.92 percentage points, 95% CI: [0.50, 3.10]). Additionally, there is no significant difference in the performance of the standard version (432 bit, no extraction blur) and PDQ. The same holds for the 256-bit variant. @hard-negative-example shows an example of this kind of edit, where the axis labels are changed, while the rest of the figure is untouched.

#figure(
  grid(
    columns: (1fr, 1fr),
    gutter: 8pt,
    image("assets/hard-negative-sine-original.png", width: 100%, alt: "Sine wave with axes labelled x and y."),
    image("assets/hard-negative-sine-axis-labels.png", width: 100%, alt: "The same sine wave with axes labelled u and g(u)."),
  ),
  caption: [The original sine-wave figure (left) and its axis-label edit (right). The horizontal label changes from $x$ to $u$ and the vertical label changes from $y$ to $g(u)$.],
) <hard-negative-example>

This demonstrates a significant limitation of MathHash: It struggles to distinguish figures where the axis labels of a figure are changed. We hypothesize that this is because the axis labels will fall into the same angular and radial bins, while resulting in very similar direction components, and thus very similar AROP vector descriptors. We suggest that future work can investigate adding a second-stage step (possibly using OCR) to MathHash, which could detect changes in the axis labels of a figure specifically (see @future-work-axis-labels).

However, if we look at the results of the other modifications, we can see that MathHash performs very well on this measurement. It falls clearly behind VisHash and PDQ only on bar value or bin edits (92.53% vs 99.22% and 94.88% respectively).

#hard-negative-pairwise-table(hard-negative-data, "All", [
  Pairwise differences in strict win rate for all edits. Cells show the row score minus the column score and its pointwise 95% paired bootstrap interval in percentage points. $dagger$ marks intervals that include zero.
]) <hard-negative-pairwise-all>

#benchmark-table(
  hard-negative-data,
  metric: "Strict pairwise win rate",
  row-heading: [*Edit category* \ Strict pairwise win rate (%)],
  row-label: row => if row.aggregate { strong(row.label) } else { row.label },
  caption: [Strict pairwise win rates by edit category. Edit categories can overlap.],
) <hard-negative-scores>

#hard-negative-pairwise-table(hard-negative-data, "Other content edits", [
  Pairwise differences in strict win rate, excluding axis-label-only edits. See @hard-negative-pairwise-all for the cell notation.
]) <hard-negative-pairwise-no-axis-labels>
