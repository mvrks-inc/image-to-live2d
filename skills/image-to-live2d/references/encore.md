# Building hand shapes and one-shot gestures

The [model ZIP](edition.md) starts with a wave, open-palm presentation, finger point and finger heart. It also includes a peace sign, thinking pose, thumbs-up, fist pump and thumbs-up with a wink where supported. For a new model, [register hand shapes](full-rig.md) on the main arm set by `body.wave_side` and pointing shapes on both arms.

The wave, diagonal point, finger heart and five additional gestures coordinate the hand with the face and gaze. They need both eyelids and the performing arm's shoulder, elbow, wrist, depth and hand selector. The thinking pose also needs `body.neck.jaw`. Both thumbs-up gestures pass through Fist on the way to Good and back.

Preview each gesture first with the normal face, then with a held expression. The expression can take priority on shared controls. Mouth opening stays available for speech. If a coordinated movement does not fit the model, an existing gesture keeps its original path.

## How the hand shapes change

The table uses the production names in `edition.py`. See [Making the model ZIP](edition.md) for the names shown in the ZIP.

| Gesture | Held drawing | What to look for |
|---|---|---|
| `wave` | Palm | The hand turns out beside the face. Follow the wrist through each change of direction. |
| `present` | Offer | The palm turns up and comes to rest nearly level. |
| `excited` | Peace | Both raised fingers stay visible beside the face as the character tilts their head and smiles. |
| `think` | Chin | The fingertip arrives first, then the chin settles onto it and the eyes look up. Keep the lips clear. |
| `fist_pump` | Fist | The character smiles through a large lift and a smaller second lift. The fist stays closed. |
| `thumbs_up` | Good | The thumb opens beside the face as the character smiles. |
| `thumbs_up_wink` | Good | The thumb stays up through the wink. The other eye stays open. |
| `point` | Point or PointSide | On the diagonal reach, the eyes return to the viewer while the finger stays up. Check [all three directions](point.md). |
| `love` | Mini | The thumb and index finger stay together as the wrist tilts and the eyes close in a smile. |
| `shrug` | Offer | The palm turns upward with the shoulder. |

Use `--add-motion shrug` to include the shrug.

Choose the held pose and its duration first. The shoulder stays on its arc and the forearm can shorten in projection. The elbow and wrist travel together, easing into and out of the hold. The hand turns around the middle of each stroke.

## Choosing a transition

- For an open palm turning over, rotate through the measured `Side` view on the way up and back. Keep the thumb on the correct side of the wrist.
- For a gesture with folded fingers, the resting hand gathers from the little finger inward. The two drawings turn toward the forearm axis and shorten to a shared profile. Time each `ParamSignL` or `ParamSignR` switch to a close match between the two silhouettes. The fingers ease out into the held drawing. The return reverses this sequence.
- The builder measures that profile from the resting finger roots, tips and wrist. On a custom sheet, `Relax.fold` sets the fraction of finger length beyond the knuckles visible during the curl (0.2 to 1). Keep the Relax slot for its reference. The open Relax drawing stays hidden during the grip. Rebuild from the measured project to bind this deformation. Rigs without the shared grip use the intermediate drawing.

In the SDK preview, compare the frames around the turn with the wrists aligned. A stepped selector may appear one frame later than its key. Look for a jump in hand length, a flash of the opposite side of the palm, or fingers opening during a closed hold. Check the wrist anchors, the drawn finger direction and the projected curl.

## Checks

- Use `edition.py --list` for gesture names and `edition.py` on the checked build to make the delivery ZIP. The hand measurements and drawing numbers come from that build.
- The arm solver estimates the on-screen fingertips in each frame from the finger shape, curl and spread for the palm, the arm and wrist angles and the shoulder position. If it cannot keep a margin of 1.2% of the canvas's short side, it stops. Review the hand shape measurements, the arm direction and when the hand opens.
- Render the ZIP you actually hand over with the SDK, and check the wrist connection, double display, the sleeve and forearm, the screen edges, and the overlap of mouth opening with held expressions. Include the transition into the gesture and the return to rest.
