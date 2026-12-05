= Methodology <methodology>

In this section we describe our newly introduced method (MathHash) for perceptual hashing, specifically tuned for mathematical figures. We also describe the datasets we constructed to evaluate our method against existing perceptual hashing algorithms, and the evaluation methodology we use to compare the different methods.

#include "specialized_method.typ"

#include "dataset_construction.typ"

#include "benchmark_protocol.typ"

== Aligned PDQ <aligned-pdq>

We also introduce two new variants of the PDQ algorithm. These variants first apply an alignment step, either the alignment step from our method (@specialized_method-normalization), or the alignment step from VisHash @oyen_vishash_2021. We then apply the PDQ algorithm to the aligned images. These variants are referred to as PDQ (MathHash alignment) and PDQ (VisHash crop). We include these variants in our evaluation to see if the alignment step from our method can improve the performance of an existing perceptual hashing algorithm. Keeping PDQ as the hashing step allows us to isolate the effect of the alignment step (including the preprocessing steps), and see if it is beneficial when used before PDQ.

For both of these, we used the respective alignment algorithm's preprocessing steps. PDQ (MathHash alignment) receives the masked, cropped, and normalized greyscale image from our method (after steps 1 and 2), and then applies the PDQ algorithm to this image. PDQ (VisHash crop) receives the cropped full-colour image from VisHash, and then applies the PDQ algorithm to this image.

== Content-adaptive hashing <content-adaptive-hashing>

In addition to evaluating the performance of different perceptual hashing algorithms, we also evaluate whether content-adaptive hashing can be used to improve the performance of perceptual hashing algorithms. If we could predict which perceptual hashing algorithm performs best on a given image, we could use this prediction to improve our overall performance. We use an oracle to estimate the potential improvement from selecting a hashing algorithm separately for each source image.

For each source image, we select the algorithm with the highest weighted score across its transformed queries. The selected algorithm therefore is fixed across those queries. We do this separately for the MRR and Recall\@5. Since this oracle would perfectly select the best-performing algorithm for each image, it will give us an upper bound on the performance increase that could be achieved by content-adaptive hashing in this selection setting.

We decided to make the oracle per source image, rather than per transformation, as this is the question we wished to answer with this evaluation. A per-transformation selector would have to predict from the query alone both which transformation was applied and which algorithm handles it best. As we expect this to be considerably harder, we evaluate content-adaptive hashing per source image, which is closer to what a practical selector could do in a real world scenario.

We pool the images across the test datasets of the three different image kinds. Then, for each source image, we select the algorithm that performs best on the image. To save processing time, we reuse the results of the evaluation, and therefore do not run the hash match against the pooled dataset, but only against the individual datasets.

== Synthetic dataset with a focus on hard negatives <hard-negative-dataset>

In the main evaluation, we use a set of real-world images. While this set covers a wide range of types of mathematical figures, it lacks images that are truly very similar but not the same. We therefore also evaluate the performance of the algorithms on a set of hard-negative images. These images are intentionally very similar to each other, but not the same. 

To get these images, we wrote a generator that, based on a YAML file, would generate a Matplotlib figure. This YAML file also describes a set of modifications that can be applied to the figure. These figures are then saved as images. The modifications include things like changing the angle of a line, changing axis labels, adding or removing a shaded region, etc. All changes are made such that the modified figure is similar, but substantially different in content. Note that changing even a small element that changes the content, such as the axis label, counts as a different figure, even when the plotted content is identical.

We wrote the YAML files with the help of a large language model (LLM), namely OpenAI's GPT-6 Luna, which we accessed through the Codex desktop client in November 2026. The model wrote 200 YAML files, each describing one base figure and the modifications that can be applied to it. 

We group the YAML files into 108 families of figures. The files within a family show the same underlying mathematical concept, but with different visual representations. This grouping was done based on the LLM output.

We manually checked every rendered figure, both the original and its modified versions. We verified that each original is a coherently structured mathematical figure, and that each modification meets the criteria described above: the modified figure is similar to the original, but differs from it in content. None of the definitions were rejected. The full set of YAML files, and the generator, are available in the #link("https://github.com/josja-k/master-thesis")[project repository].

For each comparison, the reference set contains the true original image, and one modified version. We query the reference set with transformed versions of the true original image, using the same transformations as in the main benchmark, excluding full colour inversion (@full-colour-inversion). We report the strict pairwise win rate: the percentage of queries for which the original ranks ahead of the modified version. Ties count as failures, because they do not demonstrate that the algorithm is able to discriminate between the original and modified version. Comparing one modification at a time allows us to evaluate the performance of the algorithms on each kind of modification separately. 

The strict pairwise win rate only measures whether an algorithm ranks the original ahead of one specific modified version. It does not measure how well the algorithm retrieves the original from a larger reference set, which is what the main benchmark (@benchmark_protocol) evaluates. We report this metric separately for each kind of modification. Additionally, we calculated the pairwise bootstrap confidence intervals for this performance, using 100,000 bootstrap resamples of the 108 families. We, again, resample based on the families, to ensure that we keep dependent samples together. We report the 95% confidence intervals for this metric.
