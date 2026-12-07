== Benchmark protocol <benchmark_protocol>

In order to evaluate how different perceptual hashing algorithms perform on different types of images and transformations, we design the following evaluation methodology.

This methodology is designed to be extensible, so that it is easy to adapt the evaluation to the specific datasets, transformations, and algorithms that are relevant to a particular domain. We now use it to evaluate our novel method against several existing perceptual hashing algorithms on three different datasets, and a set of 37 transformations.

First, we take a set of images, and calculate the perceptual hashes for each image using the algorithms under evaluation. This is our reference set. Then, we apply a set of transformations to each image, calculate the perceptual hashes for the transformed images, and then compare those hashes to the reference hashes. We then calculate various metrics related to how well the algorithm is able to find the original image in the reference set when queried with the transformed image.

All methods are evaluated on the same transformations (see @transformations), against the same reference set within each dataset. This allows us to compare methods on the same set of source images, and to examine how the different methods compare on the different transformations on those images.

We report our results on the `test` splits of the photographs and patents datasets, and on the `test_alt` split of the maths dataset. The exceptions are the ablation study, which we ran on the validation splits (@ablation-study), the comparison between the original and alternate maths test splits (@alternate-test-set), and the evaluation on our synthetic hard-negative dataset (@hard-negative-dataset, @hard-negative-results).

These evaluations were run separately for each dataset. We do not expect to have many cross-dataset distractors, as our datasets are designed to be representative of different image types. Each query image (transformed image) has one dedicated original image in the reference set. The source image is the only positive match. We treat all other images in the reference set as negatives.

=== Metrics

Our metrics combine two lines of prior work. Evaluations of perceptual hashing algorithms typically treat the task as detection, and report ROC curves or the true positive rate at a fixed, low false-positive rate @monga_perceptual_2006 @morra_benchmarking_2019, or the distribution of Hamming distances between the hashes of original and modified images @mckeown_hamming_2023. As we treat near-duplicate detection as a retrieval task as well, we add the rank-based metrics that are common in retrieval evaluations, such as Recall\@$k$ and MRR @lee_unified_nodate @li_qwen3-vl-embedding_2026.

The metrics we use are the following:
- *MRR* (Mean Reciprocal Rank) - The average of the reciprocal ranks ($1 / "rank"$) of the original image in the list of reference images. This metric rewards placing the original image near the top of the ranking and is most sensitive to changes at early ranks.
- *Recall\@$5$* and *Recall\@1* - The proportion of queries for which the matching original appears among the top five results or as the first result, respectively. Recall\@5 is particularly useful for applications where a user is searching for an image, where the user wishes to find the image in the first few results. Recall\@1 is useful for applications where the best match will always be selected.
- *Mean normalized Hamming distance* - The mean of the Hamming distances between the transformed image's hash and the original image's hash, normalized by the length of the hash. We report this metric only for algorithms that produce a fixed-length binary hash, and thus omit it for VisHash.
- *TPR at 1% FPR* and *TPR at 0.1% FPR* - The true positive rate (TPR) at a false-positive rate (FPR) of 1% and 0.1%, respectively. To calculate these metrics for each algorithm and transformation, we first calculate, for each threshold ($t$), how many of the matching and non-matching reference images are within that threshold of the transformed image's hash. We pool these counts over all queries in each dataset split, so the FPR is the fraction of non-matching query-reference pairs within the threshold. We then calculate the TPR and FPR at each threshold, and linearly interpolate the resulting ROC curve at FPR values of 1% and 0.1% to get the TPR at those FPR values. This metric is most relevant for applications where we want to automatically detect near-duplicate images, and we want to ensure that we have a low false-positive rate. Note that this metric is only an estimate, and not necessarily possible to achieve exactly, as the FPR may not be exactly 1% or 0.1% for any concrete threshold.

We report MRR, recall, TPR, and mean normalized Hamming distance as percentages. Differences between these scores are in percentage points.

We compare and rank the binary hashes using Hamming distance. For VisHash, we compare the 144 signed integers using a normalized Euclidean distance ($d(a,b) = norm(a - b)_2 / (norm(a)_2 + norm(b)_2)$), following the implementation provided by the authors#footnote(link("https://github.com/GoFigure-LANL/VisHash")). We define the distance between two all-zero signatures as zero. The distance between a non-zero and all-zero signature is defined as one.

Note that, for the rank-based metrics, if there is a tie in the distance between the transformed image's hash and multiple reference images' hashes, we take the worst rank for the original image. This gives a conservative score when multiple reference images result in the same distance from the query image.

Which metric is most relevant depends on the application that the perceptual hashing algorithm is being used for.

=== Transformations <transformations>

In order to give an overall score for each algorithm, we combine the results for different transformations into a single score. For the unweighted score, we average the metric over the 37 transformations and the unchanged baseline. For the weighted score, we group the transformations into five categories (geometric, photometric, filtering and distortion, resolution changes, and overlays). We average the metric within each category, then average the five category scores. We exclude the unchanged baseline and full colour inversion from the weighted score (see @full-colour-inversion).

The second method ensures that categories with more tested transformations are not overrepresented in the final score. We report both scores. We calculate this weighted average metric for the MRR and the Recall\@5, and report these metrics separately per dataset.

In addition to the weighted MRR and Recall\@5 themselves, we also report the confidence intervals for these metrics. We use paired bootstrap resampling to calculate the confidence intervals, with $10000$ bootstrap samples. Queries derived from the original images are dependent, so we resample source images together with their transformations. The same resampled images are used for each algorithm, and we calculate the weighted MRR and Recall\@5 the same way as before, so that the comparisons are fair and consistent. The transformation set is unchanged.

We report pointwise $95%$ confidence intervals using the 2.5th and 97.5th percentiles of the bootstrap samples. Furthermore, we calculate confidence intervals for both the individual algorithm's score, and for the difference between the algorithms. The confidence intervals for the difference between algorithms are particularly useful, as they show whether the difference is statistically significant. If the confidence interval for a given difference does not include zero, we can consider that difference statistically significant at the nominal $5%$ level.

@transformation-table, in @transformation-appendix, lists the 37 transformations, the category each belongs to, and the unchanged "original" image. Percentages for cropping, padding and shifts are relative to the original image dimensions. All image values range from $0$ to $255$, and are clamped to this range.

We did not attempt to weight the transformations based on how likely they are to occur in practice, as this is highly dependent on the application. The same applies to the severity of the transformations. Instead, we report the results for each transformation separately, so that the reader can see how each algorithm performs on each transformation. We encourage readers to apply our evaluation methodology to their own datasets and transformations.



Each transformation is applied independently to each image. Transformations involving randomness (e.g. noise) are applied with a fixed random seed, to ensure that the image is reproducible.

While doing preliminary experiments on the validation set, we found that the full colour inversion transformation was particularly adversarial to most algorithms. We do not believe full colour inversion is a realistic scenario for most applications, and as such assume a use case where this transformation is not expected to occur. We decided to exclude this transformation from the weighted average MRR and Recall\@5 scores we report. Note that unweighted scores still include this transformation. See @full-colour-inversion for a discussion of the results on this transformation.

#block(breakable: false)[
  === Algorithms under evaluation

  The four MathHash configurations all encode structure and detail orientation histograms using Haar contrast signs (@specialized_method).

  #set par(justify: false)
  #table(
    columns: 3,
    inset: 5pt,
    align: left + top,
    stroke: 0.4pt + luma(75%),
    table.header([*Algorithm*], [*Method*], [*Hash representation*]),
    [MathHash], [Unaligned, no extraction blur], [$432$ binary bits],
    [MathHash (256)], [Unaligned, no extraction blur], [$256$ binary bits],
    [MathHash (extraction blur)], [Unaligned, with extraction blur], [$432$ binary bits],
    [MathHash (aligned)], [Foreground crop, with extraction blur], [$432$ binary bits],
    [aHash], [Downsampled pixel intensities relative to their mean], [$64$ binary bits],
    [dHash], [Horizontal differences between neighbouring downsampled pixels], [$64$ binary bits],
    [pHash], [Low-frequency DCT coefficients relative to their median], [$64$ binary bits],
    [PDQ (evaluated in @dalins_pdq_2019)], [DCT-based], [$256$ binary bits],
    [PDQ (MathHash alignment)], [PDQ on the aligned MathHash variant's normalized greyscale input (@aligned-pdq)], [$256$ binary bits],
    [PDQ (VisHash crop)], [PDQ on the full-colour image cropped to VisHash's window (@aligned-pdq)], [$256$ binary bits],
    [VisHash @oyen_vishash_2021], [Binned relative brightness of neighbouring patches], [$144$ signed integers from $-3$ to $3$],
  )
]

We included aHash, dHash and pHash as they are simple baselines for intensity, differences, and frequency-based hashing. We included PDQ as it is an established 256-bit perceptual hashing algorithm that is used in practice. Finally, we included VisHash as it is designed for a similar kind of image as MathHash, and is thus a good baseline to compare against.

PDQ also outputs a quality score, which indicates whether an image contains enough detail to produce a reliable hash @dalins_pdq_2019. In practice, images with a low quality score may be skipped. We do not use this score. Instead, we always perform the retrieval, for every query, so that the query and reference sets are the same for every algorithm.

The implementations and evaluation scripts are available in the #link("https://github.com/josja-k/master-thesis")[project repository]. We use ImageHash version `4.3.2` for aHash, dHash and pHash, with the default hash size of $8 times 8$ bits. PDQ uses the `pdqhash` package, version `0.2.8`. VisHash uses the upstream default settings from #link("https://github.com/GoFigure-LANL/VisHash/tree/6b25ac22dab887f66a3642c7bbbc9d02dc1ff940")[commit `6b25ac2`], with scikit-image version `0.25.2`. MathHash uses our implementation with the parameters described in @specialized_method. Image processing and numerical calculations use OpenCV version `5.0.0` and NumPy version `2.5.4`.
