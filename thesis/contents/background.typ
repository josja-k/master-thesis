= Background and related work <background>

== Perceptual hashing

Perceptual hashing is a technique for generating a compact representation of an image, such that perceptually similar images have similar representations. These hashes are generally resistant to some forms of modification to the images, such as colour adjustments, compression, or resizing. Specific methods are even robust against more significant changes, such as geometric distortion or cropping @kozat_robust_2004. This technique can be used for several applications, most notably content authentication and image retrieval @swaminathan_robust_2006. Content authentication aims to detect content-changing modifications (or forgeries), while being tolerant to content-preserving modifications. Perceptual hashing for image retrieval, instead, is for finding perceptually similar or near-duplicate images among a large dataset. This is notably distinct from semantic image retrieval @zhou_survey_2025.

Typically, the structure of a perceptual hashing algorithm consists of three steps: preprocessing, feature extraction, and hash generation @zhou_survey_2025. Preprocessing normalizes the image, for example by resizing it to a fixed size, or converting it to greyscale. Feature extraction then aims to extract a stable representation of the image contents, which may be in different forms, such as a vector of numbers, or a set of local features. Finally, hash generation converts this abstract representation to a hash, often a fixed-length binary sequence, which can then be used for comparison with other hashes.

We adapt the four-category taxonomy of Ou and Rhee (2010) @ou_survey_2010 and use the category names from Zhou et al. (2025) @zhou_survey_2025. We also add learning-based methods as a fifth category, which Zhou et al. (2025) discuss separately. Some methods combine techniques from several categories.

The first of these categories is transformation-based methods, which first transform the image into a different domain, then construct the hash based on the properties of the transformed image. An example of this method is the discrete cosine transform (DCT)-based method used for PDQ, which is described and evaluated, though not introduced, in Dalins et al. (2019) @dalins_pdq_2019.

The second category, local feature-based methods, uses local features of the image to construct the hash. An example of this is the method introduced by Lv and Wang (2012) @lv_perceptual_2012, which uses Scale-Invariant Feature Transform (SIFT) with the Harris criterion to extract local features from the image, which are then embedded into a hash using shape contexts.

In the third category, dimension reduction-based methods, the image is treated as a high-dimensional piece of data, which is first reduced to a lower-dimensional representation while preserving relevant image details. This lower-dimensional representation is subsequently used to generate the hash. An example of this category is Kozat et al. (2004) @kozat_robust_2004, which uses SVD as part of its hashing.

The fourth and final category introduced in the original taxonomy from Ou and Rhee (2010) @ou_survey_2010 is statistical feature-based methods. These methods use statistical properties to generate the image hash. An example of this technique is the average hash (aHash), described by Krawetz (2011) in a blog post @krawetz_looks_2011, which downscales the image to $8 times 8$ pixels and generates a hash based on whether each pixel is brighter or darker than the average brightness of the image.

Finally, the fifth category is learning-based methods. These are further divided into supervised and unsupervised methods. They use machine learning techniques to learn a mapping from images to hashes. An example of this method is introduced by Qin et al. (2021) @qin_perceptual_2021.

== Robustness and discriminative power

An important trade-off in perceptual hashing is between robustness and discriminative power. Robustness refers to the ability for the hash to remain similar to the original hash under content-preserving modifications. Discriminative power, on the other hand, refers to the ability for the hash to be significantly different for perceptually different images, including content-changing modifications of the original image. These two properties are often at odds @monga_perceptual_2006, as increasing the invariance of the hash to content-preserving modifications also increases the odds that two different images collide.

Different perceptual hashing methods behave differently on different types of images @oyen_vishash_2021 @situ_document-image_2025 @huang_bimodal-frequency-aware_2026. Specifically, in cases where small content changes in the image only affect a small part of the image, such as small text changes in document images, existing methods often fail to detect these small textual changes @situ_document-image_2025.

Based on our literature review, the exact performance of different perceptual hashing methods on different types of images is an underexplored area. Bhattarai et al. (2020) @bhattarai_diagram_2020 discuss that certain image types, like binary patent diagrams, lack features such as texture, colour, and intensity information. We hypothesize that this limited visual complexity makes it difficult for existing methods to generate a sufficiently discriminative hash.

This hypothesis is consistent with the VisHash paper, which finds that their relative-brightness technique outperforms some frequency-based methods in this domain @oyen_vishash_2021. It is also consistent with the findings of Huang et al. (2026) @huang_bimodal-frequency-aware_2026, where existing methods for natural images are found to struggle with screen content images. They note that these images have high-contrast edges, repetitive structures, and mixed text-graphics layouts.

== Evaluations

Evaluations for perceptual hashing methods typically take a dataset of images, then apply a set of transformations to these images. Then, the hashes of the original and transformed images are compared against the other hashes in the dataset. The performance is measured based on how well the hashes of the transformed images match the hashes of the original images, in relation to how well they match the hashes of other images in the dataset @mckeown_hamming_2023. This is typically done using metrics such as the ROC curve, recall, and precision @monga_perceptual_2006 @mahmud_comparative_2026.

The transformations used in these evaluations differ between different papers. Generally, they include compression, added noise, contrast changes, and brightness changes @zhou_survey_2025. Additionally, especially for perceptual hashes for content authentication, geometric transformations, cropping, and rotation are also used. Aggressive transformation methods include overlaying watermarks or text @dalins_pdq_2019. These methods are applied both separately and in combination @zhou_when_2023 @monga_perceptual_2006.

Some methods try to normalize or align the images before generating the hash, to reduce the effect of geometric transformations. For example, Wang et al. (2020) @wang_image_2020 use an image alignment step.

Generating the near-duplicates, rather than finding them in the wild, has the advantage that it allows for a more controlled evaluation, as the exact transformations applied to the images are known. McKeown and Buchanan (2023) @mckeown_hamming_2023, for example, apply seven content-preserving modifications to a random subset of 250,000 images, and compare the Hamming distance between each modified image and its original with the distances between unrelated images. Additionally, it saves the effort of having to label which images in a large dataset are near-duplicates of each other @oyen_vishash_2021. However, it has the disadvantage that it may not accurately reflect the types of transformations that occur in practice, and may not accurately reflect the distribution of these transformations @zhou_when_2023.

When creating a dataset, it is important to prevent leakage between the test/train/validation splits. This means that the same image should not be present in multiple splits, and that near-duplicates of the same image should also not be present in multiple splits @biloshchytska_multilevel_2026. One way to accomplish this is to ensure that the original image and all its transformed versions belong to the same split.

Many studies use independently constructed datasets for evaluation, which makes it difficult to compare results between different papers @biloshchytska_multilevel_2026.

It is important for a perceptual hashing algorithm that is intended to be used on large datasets to have a very low false-positive rate, as even a small false-positive rate can result in many false-positive matches on these large datasets @morra_benchmarking_2019.

Zhou et al. (2023) @zhou_when_2023 find that, when constructing a dataset of images, in order to get a good evaluation of the performance of the algorithm under test, it is important to have a good set of images from the same semantic category. These should be images that are perceptually similar, but non-matching @morra_benchmarking_2019. Biloshchytska et al. (2026) @biloshchytska_multilevel_2026 explicitly find that random negative pairs may be too easy for the algorithm to detect, and that negatives sharing image contents (in this case, layouts, block counts, textual labels, etc.) help expose false positives.

Biloshchytska et al. (2026) @biloshchytska_multilevel_2026 find that, when evaluating near-duplicate detection methods, it helps to evaluate the performance of the algorithm under test on different types of transformations separately, rather than reporting only aggregate metrics. This gives more insight into the performance characteristics of the algorithm, and can help identify specific failure modes. 

== Combining multiple perceptual hashing methods

In perceptual hashing, there are several different ways to use multiple perceptual hashing algorithms together. One way is to apply multiple algorithms to the same image, then combine the resulting scores into a single score, by taking a weighted average of normalized scores @biloshchytska_multilevel_2026. 

Another way to combine the strengths of multiple methods is to use features from different domains inside a single hashing algorithm @cao_perceptual_2024. Similarly, you can also change the contribution factors of different features based on the content of the image @zhang_robust_2026. Finally, you can adapt how hashes are looked up based on the content of the image @harmanci_content_2010.
