== MathHash: a perceptual hashing algorithm for mathematical figures <specialized_method>

We introduce a novel perceptual hashing algorithm optimized for mathematical figures, which is based on treating the structural content and details of the figure separately. See @results for the results of our evaluation of this method against existing perceptual hashing algorithms. We also introduce a number of variants of this method, which make different trade-offs.

=== Motivation

Mathematical figures are often constructed from a few lines, curves, and labels. Related work on binary diagrams highlights that there is a small amount of texture and colour information present @bhattarai_diagram_2020. Oyen et al. show that sparse technical drawings (like those used in patents) can produce uninformative signatures in existing perceptual hashing algorithms @oyen_vishash_2021. We hypothesize that this is also the case for mathematical figures, which can also contain large, featureless regions.

These findings motivate investigating a perceptual hashing algorithm that explicitly captures the structure of the figure, while also capturing the details. We hypothesize that combining an outline representation and one based on the dark strokes and labels in the figure retains complementary information that either representation alone would miss. Zhang et al.'s AROP features provide a way to encode both the location and orientation of features in a figure @zhang_sketch-based_2016. This makes AROP a good starting point for encoding our complementary representations of the figure. We investigate whether encoding these representations as a binary hash can result in a perceptual hashing algorithm that outperforms existing methods.

=== Proposed method

Our method consists of the following five steps:

*Step 1:* Identify and mask the foreground of the image. \
*Step 2:* Normalize the image. \
*Step 3:* Construct the structural and detail representations. \
*Step 4:* Generate a vector descriptor of the structural and detail representations. \
*Step 5:* Convert these vector descriptors into hash values, and combine them.

@mathhash-pipeline shows the intermediate results of steps 1 to 4 for an example figure. We detail the steps below. We encourage the reader to refer to the implementation of our method, which is available at #link("https://github.com/josja-k/master-thesis")[`github.com/josja-k/master-thesis`].

#let pipeline-dir = "../../presentation/figures/maths/"
#let pipeline-panel(file, label, border: false) = {
  let img = image(pipeline-dir + file, width: 100%)
  stack(
    spacing: 4pt,
    if border { rect(stroke: 0.5pt + luma(35%), inset: 0.75pt, img) } else { img },
    align(center, text(size: 8pt, label)),
  )
}

#figure(
  {
    set par(justify: false)
    grid(
      columns: (1fr, 1fr, 1fr),
      column-gutter: 10pt,
      align: bottom,
      pipeline-panel("01-original.png", [(a) Original], border: true),
      pipeline-panel("02-foreground-whitened.png", [(b) Step 1: foreground mask], border: true),
      pipeline-panel("03-normalized.png", [(c) Step 2: normalized to $256 times 256$], border: true),
    )
    v(8pt)
    grid(
      columns: (1fr, 1fr, 1fr, 1fr),
      column-gutter: 8pt,
      pipeline-panel("04-structure.png", [(d) Step 3: structure]),
      pipeline-panel("05-details.png", [(e) Step 3: details]),
      pipeline-panel("06-arop-structure.png", [(f) Step 4: AROP, structure]),
      pipeline-panel("07-arop-details.png", [(g) Step 4: AROP, details]),
    )
  },
  caption: [Intermediate MathHash results for `image_02345.png` from the maths validation set. In (f) and (g), the blue lines show the 8 angular and 4 radial AROP regions, and the red marks show the most common gradient orientation in each region. Step 5 turns the two AROP histograms into the binary hash. Original figure: Figure 5.15 from #link("https://appliedcombinatorics.org/book/s_graphs_eulerham.html#fig_graphs_eulerexample")[_Applied Combinatorics_], 2017.3 edition. © 2006–2025 Mitchel T. Keller and William T. Trotter, #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0]. The derived panels are also under #link("https://creativecommons.org/licenses/by-sa/4.0/")[CC BY-SA 4.0].],
) <mathhash-pipeline>

=== Foreground masking (step 1)

First, we convert the image to greyscale and limit the dimensions of the image to a maximum of $4096$ pixels in either dimension. This ensures that we do not attempt to process images that are excessively large, which would take a long time for little benefit.

We retain pixels with greyscale intensities at or below the Otsu threshold as foreground @otsu_threshold_1979 (see @thresholding). In informal experiments on the validation set, this masking procedure removed the background while retaining relevant foreground features.

We also tried specifying a fixed threshold, and found through our ablation testing (@ablation-study) that this resulted in worse performance on mathematical figures for the `downscaled_2x` and `downscaled_4x` image transformations in our benchmark (@transformations). We hypothesize that this is because the downscaling process made the thin or grey lines even lighter, which would then cause them to be removed by the fixed threshold in the downscaled version. As a result, the downscaled image would no longer match the original. The Otsu threshold, in contrast, adapts to the overall lighter image.

=== Normalization (step 2) <specialized_method-normalization>

For MathHash (aligned), we use the number of foreground pixels in each row and column to find the 0.5th and 99.5th percentiles of the foreground coordinates along each axis. We add a 3% (fixed heuristic) margin on each side and crop to the resulting bounding box. The percentiles reduce the effect of isolated foreground pixels on the crop. The other variants are unaligned.

This cropping can reduce the sensitivity to whitespace and displacement, but if it goes wrong, it can cause significant changes in the resulting hash. We therefore evaluate this alignment step separately (see @ablation-study), and retain the full image in the base configuration.

For every variant, we set background pixels to white and resize the entire image or foreground crop to fit within $256 times 256$ pixels while preserving its aspect ratio. We then centre the resized image on a white $256 times 256$ canvas.

We preserve the aspect ratio as we want to retain the relative positions and angles of the lines in the image. Finally, we resize to $256 times 256$ pixels as this is a trade-off between retaining enough detail and keeping the processing time reasonable. Further research could investigate whether a different size would be more suitable. A static size makes the subsequent steps of the method easier to implement, as they do not have to account for different image sizes.

=== Structural and detail representations (step 3)

Next, we generate two complementary representations of the image, which we call the "detail" and the "structure". Detail is a threshold mask that emphasizes dark and densely filled regions, including labels and thick strokes, while structure is an edge mask that emphasizes the outlines of the image contents. These representations may overlap. We confirm that each representation captures complementary information in our ablation study (@ablation-study), where we show that using both representations together results in better performance than using either representation alone, even at the same hash size.

When extraction blur is enabled, we apply a $5 times 5$ Gaussian blur to the image before generating these representations. We omit extraction blur from the base configuration because it reduced the performance of the algorithm on the validation datasets, but we include it as a variant as it may be beneficial in certain scenarios with a different trade-off between noise suppression and loss of small details.

The detail component aims to capture parts like the relevant (thick) lines, and any labels. We construct the detail component by taking any pixels of the image with an intensity strictly below a fixed threshold of $205$. These details are generally dark or densely filled regions. When extraction blur is enabled, these regions tend to remain darker after blurring than thin lines, which are then left to the structure component. We then remove any connected components that contain fewer than $4$ pixels, to remove small, isolated components that may represent noise. This step may remove meaningful information, such as small dots or thin text strokes. In our ablation study, however, disabling this filter did not significantly change performance on any test split (@test-ablations).

In the case that no pixels survive into the detail mask, we fall back to the Otsu threshold (@thresholding) @otsu_threshold_1979. We then recompute the detail mask from the same image, taking the pixels at or below the Otsu threshold, and again remove any connected components that contain fewer than $4$ pixels. This fallback is needed when the image contains no regions darker than $205$, for example when the figure in it is drawn entirely in light grey. A fixed threshold then yields an empty mask, while the Otsu threshold, which adapts to the image, still separates the foreground from the white background. We do not use the Otsu threshold for every image, because the detail mask is intended to capture regions that are dark in absolute terms, rather than relative to the rest of the image. In informal experiments on the training and validation sets, the fixed threshold also worked better than the Otsu threshold. If the mask remains empty after Otsu thresholding and component filtering, its descriptor and hash are all zero.

To get the structure mask, we apply Canny edge detection @canny_computational_1986 with low and high thresholds of $50$ and $150$. We apply it to the normalized image, after extraction blur when enabled (see @blur-step). These Canny thresholds, along with the minimum component area, the extraction blur kernel size, and the detail threshold are all fixed heuristics chosen based on informal experimentation on the validation set. These were not optimized.

We now have two black and white masks, one for the detail component, and one for the structure component.

=== Vector representation (step 4) <specialized_method-vector-representation>

To convert these two binary masks into vector representations, we use a slightly modified version of AROP (angular radial orientation partitioning) features @zhang_sketch-based_2016. 

AROP is well-suited to this task, as it retains information on both the location and the orientation of lines in the image. This is exactly what we need for our algorithm, as it should be sensitive to changes in both layout and arrangement of the lines in the image.

AROP features represent the distribution of the position (angular and radial, measured from the centre of the image) and orientation of lines in an image. For each non-zero pixel in the image, we estimate the orientation using structure tensor-based gradient orientation estimation. For a straight line, the orientation is perpendicular to the line. We treat opposite orientations as the same (e.g., 0 degrees and 180 degrees are treated as the same). Unlike Zhang et al., who get their orientations from the Berkeley edge detector they use in an earlier step, we estimate them using a structure tensor.

The structure tensor is a well-established method for estimating the orientation of lines in an image @brox_nonlinear_2006. We use the structure tensor to estimate the orientation of each pixel, rather than using orientations from our edge detector, to keep the results consistent for both the detail and structure components. We do not calculate the edges for the detail component, so we cannot use the edge detector to get the orientations for that component. The tensor smoothing we do stabilizes the estimated directions, and reduces the effect of noise.

We then construct a three-dimensional histogram, where the first two positions are the binned angular coordinate and the binned radial coordinate of the pixel, and the third position is the binned gradient orientation of the pixel. We use $8$ bins for the angular coordinate and gradient orientation, and $4$ for the radial coordinate. These are the same bin counts as Zhang et al. use, and we found that they worked well for our method.

We introduce a padding step, where we pad the image with $16$ pixels on all sides to handle the boundary cases of the orientation-finding steps. We adjust the maximum radius of the radial coordinate to not include the padded area. We chose $16$ pixels as a reasonable trade-off between retaining enough information and not adding too much padding, as the additional padding increases computational costs. After informal experimentation, we found that going above 16 pixels did not result in any changes in the hashes on the validation and training sets of mathematical figures.

The paper introducing AROP @zhang_sketch-based_2016 does not explicitly say what should happen to pixels that lie outside the outer radius. We chose to assign them to the outer radial bin, as we did not want to unnecessarily discard this information.

Before returning the final AROP vector representation, we raise each value to the power of $0.75$. This compresses the range of the values, and reduces the influence of heavily populated bins. We found, through our ablation study (@ablation-study), that this improves the performance of our method on photographs, while measured changes in performance on other types of images were small, and the confidence intervals included zero. On the test sets, which we evaluated after freezing the method, the power had a small but significant positive effect on all three datasets (@test-ablations).

At the end of this stage, we have a 256-dimensional vector representation for each of the detail and structure components of the original image.

=== Hash generation (step 5)

To turn the AROP features into a binary hash, we use the Haar wavelet transform, inspired by the method in Chatzichristofis et al. @chatzichristofis_accelerating_2010, where they encode selected Haar coefficients as bits by their signs. We adapt this method to our three-dimensional AROP features.

Binary encoding provides a number of advantages over using the vector representation directly. It is more compact, and can be compared using Hamming distance, which is fast to compute. It is also compatible with existing perceptual hashing comparison setups using binary hashes. Note that the hashes of different perceptual hashing algorithms are not compatible. Haar coefficients represent the relative contrast between the locations and angles of different groups of pixels (represented by the AROP histogram bins). This retains the information on the distribution of lines in the image, while compressing it into a binary representation.

We evaluated both Haar and DCT (discrete cosine transform) transforms, and found that Haar performed better on the validation set for photographs (see @ablation-study). The confidence intervals for the other datasets included zero for MRR, so we chose Haar as the transform for our method. On the test sets, which we evaluated after freezing the method, Haar again performed better for photographs, while the differences on maths and patents were not significant (@test-ablations). The choice to give the detail and structure components equal weight in the final hash was not tested thoroughly, and was done for simplicity.

First, we mean-center the AROP feature vector $bold(x)$ by subtracting the mean $overline(x)$ of its entries from each entry. We then apply the Haar wavelet transform to the mean-centered vector. For each selected Haar basis function $bold(phi)_k$ (see below), this gives a coefficient $c_k = (bold(x) - overline(x)) dot bold(phi)_k$, which we turn into a bit:

$ b_k = cases(1 & "if" c_k > epsilon, 0 & "otherwise"), quad "where" epsilon = 10^(-6) norm(bold(x) - overline(x)), $

and $norm(dot)$ is the Euclidean norm. A coefficient that is positive but very close to $0$ is thus set to $0$, which avoids floating-point precision issues. Because $epsilon$ scales with the norm of the mean-centered vector, this tolerance does not depend on the overall magnitude of the features.

When applying the Haar wavelet transform to the mean-centered AROP features, we first construct the three-dimensional Haar basis. After this, we select a limited number of these basis functions that we actually use in our hash. We do this to control the final size of the hash. To decide which basis functions to use, we take the first `K` basis functions, sorted by the sum of the bit-lengths of their indices, which means we select the coarsest basis functions first. We exclude the constant basis function before selecting the first `K` remaining basis functions. The coarse basis functions capture the overall structure of the input vector. With our split detail and structure components, we still capture where the details are located in our final hash. We also attempted to randomize the selection of the basis functions, and to reverse the ordering, but neither of these approaches resulted in better performance on the validation set. 

This gives us our final hash for this component, which is a binary string of length `K`. We concatenate the two hashes of the different components (structure then details) to form the final hash of length $K times 2$. Our default value for `K` is $216$. This matches the size of our combined hash ($432$) with the size of the binary encoding (3 bits per value) of VisHash @oyen_vishash_2021. We also test `K=128` (the 256-bit MathHash variant), as this would align the size with PDQ, another perceptual hashing algorithm. These hashes are then compared using Hamming distance ($d_H$), which looks at the number of bits that differ between the two hashes. To calculate the final score, we take $s(h_1, h_2) = 1 - (d_H(h_1, h_2) / (2K))$. We report this similarity as a percentage. At 100% every bit matches, and at 0% every bit differs.

=== Relationship to prior work <specialized_method-prior-work>

MathHash is based on a combination of existing techniques and new ones. Notably, the AROP features we use are very similar to the method described by Zhang et al. @zhang_sketch-based_2016 (see @specialized_method-vector-representation). Additionally, the idea of splitting the image data into two complementary representations comes from this paper. However, the exact representations we use are different.

Unlike Zhang et al. (2016) @zhang_sketch-based_2016, we use these AROP features to generate a binary hash, rather than directly using the vector representations. While Zhang et al. compare the vectors using Euclidean distance, we turn the vectors into binary hashes and compare them using Hamming distance. We use a three-dimensional tensor-product Haar transform, which we apply to the mean-centered vector, and use the signs of the coefficients to generate a binary hash. This is similar to the method described by Chatzichristofis et al. @chatzichristofis_accelerating_2010, but we adapt it to our three-dimensional AROP features. Additionally, Chatzichristofis et al. use this as an initial filter, rather than the final hash.

For our aligned variant, we use an alignment step similar to that used by Oyen et al. in VisHash @oyen_vishash_2021. Where VisHash retains 99% of image variation along each axis, our method determines the crop boundaries from the 0.5th and 99.5th percentiles of the foreground pixel coordinates along each axis, with a 3% margin on each side. 

Our contribution regarding this algorithm is the design and evaluation of the complete MathHash pipeline. Its principal design choices and experimental contributions are:
- The application of the three-dimensional Haar wavelet transform as the final step to generate a binary hash of the AROP vectors, and the selection of a subset of basis functions to control the final size of the hash.
- The exact methods chosen to generate the complementary detail and structure representations, which are different from those used by Zhang et al. @zhang_sketch-based_2016.
- Our alignment step, which is similar to that used by Oyen et al. in VisHash @oyen_vishash_2021, but with a different method to determine the crop boundaries.
- Evaluation of the method on a benchmark of several datasets, and comparison with existing perceptual hashing algorithms.
