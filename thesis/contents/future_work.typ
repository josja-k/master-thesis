== Future work <future-work>

=== Content-adaptive hashing <future-work-cah>

We evaluated whether content-adaptive hashing could be used to improve the performance of perceptual hashing algorithms. We found that, while it is theoretically possible to improve performance by selecting the best algorithm for each image, in practice this could be difficult to exploit, as errors in the prediction could nullify the performance gain. How much of this gain a practical selector could recover remains an open question.

Perhaps a more specialized hashing method could be developed that works exceptionally well on a specific type of image. Additionally, if the variable being optimized for is not MRR or recall, but instead something including, e.g., hashing or lookup time, a content-adaptive approach might be more suitable.

=== Combined transformations <future-work-combined-transformations>

We have not evaluated the performance of different perceptual hashing algorithms on combined transformations. It is possible that some algorithms perform well on individual transformations, but poorly on combinations of them. Our evaluation methodology lends itself well to evaluating combined transformations, as it is easy to add new transformations.

An additional related topic would be extracting the transformation applied to an image seen in the wild, and then using this in the evaluation to see how well different algorithms perform on this real-world transformation.

=== Combined algorithms <future-work-combined-algorithms>

We applied the alignment steps from VisHash and MathHash to PDQ. Other combinations could improve performance or change which transformations an algorithm handles well.

For example, the hashing step at the end of our method, which takes a vector representation and converts it to a binary hash, could be used on the result of the VisHash vector representation.

=== Real-world hard negative test set <future-work-hard-negatives>

Our hard negative test set was generated using a single generator. While this was useful for evaluation, it is not likely to be entirely representative of real-world hard negatives. Future work could evaluate the performance of different perceptual hashing algorithms on a real-world hard negative test set.

=== Axis label changes <future-work-axis-labels>

MathHash struggles to distinguish figures where the axis labels of a figure are changed. See @hard-negative-results. We suggest that future work could investigate adding a second-stage step to MathHash, which could detect changes in the axis labels of a figure specifically. This second stage could use OCR or another method that is able to detect both that there is a change in a certain small region of the image, and that this change is relevant to the content of the figure. We could run this after the initial matching, and thus this check can be more expensive than it could be if we had to run it on every image.

=== Thin-line figures <future-work-thin-lines>

MathHash struggles with 1-pixel line erosion on figures drawn with very thin lines, as the erosion removes almost all the lines (see @thin-line-erosion). Future work could investigate making MathHash more robust to this. We know it is possible to be robust against this, as PDQ scores well even on these images.

=== Performance testing <future-work-performance-testing>

We did not carry out any performance testing of these various methods. Future work can test the performance of MathHash, and other perceptual hashing algorithms, in terms of speed and memory usage. In particular, we could test the performance of MathHash on different image sizes, and with different heuristics, on the different variants. One heuristic that will likely change the runtime performance is the resolution of the normalized image. We used $256 times 256$ images for our evaluation, but it is possible that using a lower resolution could improve performance, while still maintaining good retrieval performance.
