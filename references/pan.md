# Reading pan, tilt, zoom and handheld

`senses.py` writes four numbers per frame pair: `dx_px`, `dy_px`, `conf`, `zoom`.

## Sign convention

`dx_px > 0` means picture content moves **right** across the frame. This is the
convention a pan **left** produces (camera turns left, world slides right).
Confirm once with `--selftest` on your own footage before trusting a direction.

## Confidence

`conf` is the phase-correlation peak height. `PAN_CONF_MIN = 0.42` was calibrated
on the synthetic selftest clip. Below it, `dx_px` and `dy_px` are written as
`0.0` and the direction must not be stated. `gates.pan` is false when more than
half the frame pairs fall below the threshold.

## What each pattern means

| Pattern | Read as |
|---|---|
| steady `dx_px` same sign, `conf` high | deliberate pan |
| `dx_px` oscillating, `handheld_energy` high | handheld |
| one frame pair with `whip_peak_px` over 20 | whip pan, treat as transition |
| `zoom_total` under 0.95 | slow push out over the clip |
| `zoom_total` over 1.05 | slow push in over the clip |

## What this cannot see

A large moving subject outvotes a slow camera pan. Rolling shutter, motion blur
and letterbox bars corrupt the estimate. Say "camera moves" rather than "pans
left" whenever `conf` is below the threshold.
