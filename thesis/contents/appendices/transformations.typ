= Benchmark transformations <transformation-appendix>

@transformation-table lists the 37 transformations used in our benchmark (@transformations), and the unchanged baseline.

#block[
  #show figure: set block(breakable: true)
  // Keep the top caption on the same page as the start of the table.
  #show figure.caption: it => block(sticky: true, it)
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
