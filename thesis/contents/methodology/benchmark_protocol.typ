== Benchmark protocol <benchmark_protocol>

In order to evaluate how different perceptual hashing algorithms perform on different types of images and transformations, we design an evaluation methodology.

This methodology is designed to be very extensible, so that it is easy to adapt the evaluation to the specific datasets, transformations, and algorithms that are relevant to a particular domain. We now use it to evaluate our novel method against several existing perceptual hashing algorithms on three different datasets, and a set of 37 transformations.

First, we take a set of images, and calculate the perceptual hashes for each image using the algorithms under evaluation. This is our reference set. Then, we apply a set of transformations to each image, calculate the perceptual hashes for the transformed images, and then compare those hashes to the reference hashes. We then calculate various metrics related to how well the algorithm is able to find the original image in the reference set when queried with the transformed image.

All methods are evaluated on the same transformations (see @transformations), against the same reference set within each dataset. This allows us to compare methods on the same set of source images, and to examine how the different methods compare on the different transformations on those images.

We report the results of most experiments on the test sets of the photographs and patents datasets, and on the alternate test set for the mathematical images. We explicitly identify when we use another split.

These evaluations were run separately for each dataset. We do not expect to have many cross-dataset distractors, as our datasets are designed to be representative of different image types. Each query image (transformed image) has one dedicated original image in the reference set. The source image is the only positive match. We treat all other images in the reference set as negatives.

=== Metrics

The metrics we use are the following:
- *MRR* (Mean Reciprocal Rank) - The average of the reciprocal ranks ($1 / "rank"$) of the original image in the list of reference images. This metric rewards placing the original image near the top of the ranking and is most sensitive to changes at early ranks.
- *Mean true positive rank* - The average rank of the original image in the list of reference images.
- *Median true positive rank* - The median rank of the original image in the list of reference images.
- *Recall\@$5$* and *Recall\@1* - The proportion of queries for which the matching original appears among the top five results or as the first result, respectively. Recall\@5 is particularly useful for applications where a user is searching for an image, where the user wishes to find the image in the first few results. Recall\@1 is useful for applications where the best match will always be selected.
- *Mean normalized Hamming distance* - The mean of the Hamming distances between the transformed image's hash and the original image's hash, normalized by the length of the hash. We report this metric only for algorithms that produce a fixed-length binary hash, and thus omit it for VisHash.
- *TPR at 1% FPR* and *TPR at 0.1% FPR* - The true positive rate (TPR) at a false-positive rate (FPR) of 1% and 0.1%, respectively. To calculate these metrics for each algorithm and transformation, we first calculate, for each threshold ($t$), how many of the matching and non-matching reference images are within that threshold of the transformed image's hash. We pool these counts over all queries in each dataset split, so the FPR is the fraction of non-matching query-reference pairs within the threshold. We then calculate the TPR and FPR at each threshold, and linearly interpolate the resulting ROC curve at FPR values of 1% and 0.1% to get the TPR at those FPR values. This metric is most relevant for applications where we want to automatically detect near-duplicate images, and we want to ensure that we have a low false-positive rate. Note that this metric is only an estimate, and not necessarily possible to achieve exactly, as the FPR may not be exactly 1% or 0.1% for any concrete threshold.

We report MRR, recall, TPR, and mean normalized Hamming distance as percentages. Differences between these scores are in percentage points.

We compare and rank the binary hashes using Hamming distance. For VisHash, we compare the 144 signed integers using a normalized Euclidean distance $\(d(a,b)=(\||a-b\||_2)/(\||a\||_2+\||b\||_2)\)$, following the upstream implementation. We define the distance between two all-zero signatures as zero. The distance between a non-zero and all-zero signature is defined as one.

Note that, for the rank-based metrics, if there is a tie in the distance between the transformed image's hash and multiple reference images' hashes, we take the worst rank for the original image. This gives a conservative score when multiple reference images result in the same distance from the query image.

Which metric is most relevant depends on the application that the perceptual hashing algorithm is being used for.

=== Transformations <transformations>

In order to give an overall score for each algorithm, we combine the results for different transformations into a single score. For the unweighted score, we average the metric over the 37 transformations and the unchanged baseline. For the weighted score, we group the transformations into five categories (geometric, photometric, filtering and distortion, resolution changes, and overlays). We average the metric within each category, then average the five category scores. We exclude the unchanged baseline and full colour inversion from the weighted score (see @full-colour-inversion).

The second method ensures that categories with more tested transformations are not overrepresented in the final score. We report both scores. We calculate this weighted average metric for the MRR and the Recall\@5, and report these metrics separately per dataset. In the table below, we show which transformations belong to which category.

In addition to the weighted MRR and Recall\@5 themselves, we also report the confidence intervals for these metrics. We use paired bootstrap resampling to calculate the confidence intervals, with $10000$ bootstrap samples. Queries derived from the original images are dependent, so we resample source images together with their transformations. The same resampled images are used for each algorithm, and we calculate the weighted MRR and Recall\@5 the same way as before, so that the comparisons are fair and consistent. The transformation set is unchanged.

We report pointwise $95%$ confidence intervals using the 2.5th and 97.5th percentiles of the bootstrap samples. Furthermore, we calculate confidence intervals for both the individual algorithm's score, and for the difference between the algorithms. The confidence intervals for the difference between algorithms are particularly useful, as they show whether the difference is statistically significant. If the confidence interval for a given difference does not include zero, we can consider that difference statistically significant at the nominal $5%$ level.

@transformation-table lists the 37 transformations, and the unchanged "original" image. Percentages for cropping, padding and shifts are relative to the original image dimensions. All image values range from $0$ to $255$, and are clamped to this range.

We did not attempt to weight the transformations based on how likely they are to occur in practice, as this is highly dependent on the application. The same applies to the severity of the transformations. Instead, we report the results for each transformation separately, so that the reader can see how each algorithm performs on each transformation. We encourage readers to apply our evaluation methodology to their own datasets and transformations.

#block[
  #show figure: set block(breakable: true)
  #figure({
  set text(size: 8pt)
  set par(justify: false)
  table(
    columns: (3.7cm, 1fr, 3.1cm),
    inset: 5pt,
    align: left + top,
    stroke: 0.4pt + luma(75%),
    table.header([*Transformation name*], [*Description*], [*Category*]),
    [`5p_right_crop`], [Remove $5%$ of the original width from the right edge.], [Geometric],
    [`10p_right_crop`], [Remove $10%$ of the original width from the right edge.], [Geometric],
    [`5p_left_pad`], [Add white padding of $5%$ width on the left.], [Geometric],
    [`10p_left_pad`], [Add white padding of $10%$ width on the left.], [Geometric],
    [`5p_right_shift`], [Shift right by $5%$ width. Fill left white, discard right.], [Geometric],
    [`10p_right_shift`], [Shift right by $10%$ width. Fill left white, discard right.], [Geometric],
    [`5p_crop_around`], [Crop $2.5%$ from each edge.], [Geometric],
    [`10p_crop_around`], [Crop $5%$ from each edge.], [Geometric],
    [`5p_pad_around`], [Add white padding of $2.5%$ at each edge.], [Geometric],
    [`10p_pad_around`], [Add white padding of $5%$ at each edge.], [Geometric],
    [`rotation_2deg`], [Rotate $2 degree$ counterclockwise, replicating borders.], [Geometric],
    [`brightness_increase`], [Add $30$ to each colour channel.], [Photometric],
    [`contrast_increase`], [Multiply contrast about intensity $128$ by $1.5$.], [Photometric],
    [`contrast_0_5`], [Multiply contrast about intensity $128$ by $0.5$.], [Photometric],
    [`gamma_0_6`], [Apply gamma $0.6$ to brighten the image.], [Photometric],
    [`gamma_1_6`], [Apply gamma $1.6$ to darken the image.], [Photometric],
    [`illumination_gradient_40`], [Add a horizontal intensity ramp from $-40$ to $+40$.], [Photometric],
    [`illumination_gradient_80`], [Add a horizontal intensity ramp from $-80$ to $+80$.], [Photometric],
    [`diagonal_illumination_80`], [Add a diagonal intensity ramp from $-80$ to $+80$.], [Photometric],
    [`full_colour_inversion`], [Replace each channel value by $255$ minus its value.], [Photometric],
    [`vignette_0_4`], [Darken towards corners, reaching $40%$ attenuation.], [Photometric],
    [`vignette_0_7`], [Darken towards corners, reaching $70%$ attenuation.], [Photometric],
    [`gaussian_blur`], [Apply Gaussian blur with a $5 times 5$ kernel.], [Filtering and distortion],
    [`jpeg_50`], [JPEG encode and decode at quality $50$.], [Filtering and distortion],
    [`jpeg_30`], [JPEG encode and decode at quality $30$.], [Filtering and distortion],
    [`gaussian_noise_10`], [Add Gaussian noise with standard deviation $10$.], [Filtering and distortion],
    [`gaussian_noise_20`], [Add Gaussian noise with standard deviation $20$.], [Filtering and distortion],
    [`unsharp_mask_1_5`], [Unsharp masking with amount $1.5$ and blur $sigma = 1.5$.], [Filtering and distortion],
    [`line_dilation_1px`], [Thicken foreground strokes using a $3 times 3$ kernel.], [Filtering and distortion],
    [`line_erosion_1px`], [Thin foreground strokes using a $3 times 3$ kernel.], [Filtering and distortion],
    [`salt_pepper_1p`], [Set $1%$ of pixels to black or white.], [Filtering and distortion],
    [`salt_pepper_3p`], [Set $3%$ of pixels to black or white.], [Filtering and distortion],
    [`downscaled_2x`], [Halve width and height using area resampling.], [Resolution changes],
    [`downscaled_4x`], [Quarter width and height using area resampling.], [Resolution changes],
    [`corner_overlay_15p`], [Add an opaque bottom-right badge, $15%$ width $times$ $10%$ height.], [Overlays],
    [`logo_overlay_20p`], [Add an opaque bottom-right logo, $20%$ width $times$ $12%$ height.], [Overlays],
    [`watermark_center_35`], [Centre "SAMPLE" text at $35%$ opacity in a $65%$ width $times$ $18%$ height region.], [Overlays],
    [`original`], [Unchanged baseline. Excluded from weighted metrics.], [N/A],
  )
  },
    kind: table,
    caption: [The 37 benchmark transformations and the unchanged baseline, grouped by category.],
  ) <transformation-table>
]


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

We exclude the PDQ quality score from the evaluation, as we wanted to keep the query and reference sets the same, and are evaluating unconditional retrieval.

The implementations and evaluation scripts are available in the #link("https://github.com/josja-k/master-thesis")[project repository]. We use ImageHash version `4.3.2` for aHash, dHash and pHash, with the default hash size of $8 times 8$ bits. PDQ uses the `pdqhash` package, version `0.2.8`. VisHash uses the upstream default settings from #link("https://github.com/GoFigure-LANL/VisHash/tree/6b25ac22dab887f66a3642c7bbbc9d02dc1ff940")[commit `6b25ac2`], with scikit-image version `0.25.2`. MathHash uses our implementation with the parameters described in @specialized_method. Image processing and numerical calculations use OpenCV version `5.0.0` and NumPy version `2.5.4`.
