# Your first model
English | [日本語](getting-started.md)

The flow from choosing an illustration to receiving the model. Do the setup (the skill, the SDK zip and image generation) in the [installation steps in the README](../README.en.md#installation) first.

## 1. Choose an illustration

The result depends heavily on the original picture. The closer it is to the conditions below, the more naturally it moves with less painting.

| Works well | Gets harder |
|---|---|
| Facing nearly front | Side view, back view |
| Full body, standing with the hands down | Waist up, chest up, hands raised or crossed, sitting (made into an A-pose picture first) |
| Both eyes open | Eyes closed, one eye hidden by hair |
| The border between the hands and the sleeves is visible | Hands behind the back or in pockets |
| Arms a little away from the body | Arms largely overlapping the body or the hair |
| Transparent or single-color background | A busy background (cut out the character first) |

When the picture is not a full body standing with the hands down, the agent first uses image generation to redraw it as a full-body A-pose (standing straight, arms lowered a little away from the body) with the same character and style, and builds from that picture. Your picture is kept as it is. If it cannot get a full-body A-pose of the same character, it does not build from the original pose. It stops and tells you what was missing.

To use someone else's picture or character, you need permission from the rights holder.

## 2. Ask

Put the illustration in your working folder, open your agent there, and ask with the file name:

> Use the image-to-live2d skill to turn `chara.png` into a Live2D model.

If there is something you care about, add it at the start. The agent does not stop to ask along the way, so what you say here is what it checks the result against.

- "Be especially careful not to change the shape of the eyes or the position of the hair ornament."
- "She has a quiet personality, so keep the motion modest."
- "Add a nod and a head shake too."

The agent asks only for what it cannot get itself, and only when it is needed, all at once before it starts. If none of these is needed, it asks nothing.

- Whether it may send your picture to OpenAI or Gemini and pay for the images, when it makes them with the API key in `.env`. It makes the five reference sheets, plus one A-pose picture only when needed, and keeps redraws within the number you allow. Add "you may make the images with the API" to your request and it will not ask. With Codex's built-in image generation it does not ask either.
- The Cubism SDK for Native zip, when it is missing and the work needs it, such as a new model
- The reference pictures (the A-pose picture only when needed, and the five sheets), when no image generation is available

It does not ask for the SDK for Web, which only the viewer uses. On first use, it tells you at the start that it is running the setup and that intermediate files of older drafts are cleaned up automatically. You do not need to answer.

## 3. Wait for the model

From here you do not need to answer anything until you get the model. The agent goes roughly in this order, checks every stage itself, and fixes what does not pass before going on.

1. If the original is not a full body standing with the hands down, redraw it as an A-pose picture. From that picture, make reference pictures of the face angles, the expressions and the hand motion. Where anything differs from your character (an ornament, the hair parting, the number of fingers), it redraws that part
2. Split the original into parts, and paint the hidden areas that show when the model moves
3. Try the turns of the face and the expressions with the head only, and check that the face looks like the original from every angle
4. Build the whole body and the hand shapes, add the gestures, and run previews and checks
5. Make the model ZIP, and preview every gesture and the expression × gesture pairs from it
6. Hand you the viewer and the previews

If breakage remains that it cannot fix, it stops there and hands the model over as a "prototype", saying where the breakage is.

The viewer (`viewer.html`) is a page that opens in your browser with a double click. Choose an expression and an idle loop, then play a gesture or reaction. You can also use the number keys for expressions and the letter keys shown on the gesture and reaction buttons. Pause or scrub through the motion with the playback bar. Use the sliders and pads to adjust the head, eyes, mouth and body. A control you move stays at that value; double-click it to let the model move it again. It only shows the model; nothing is saved. The viewer opens in Japanese if your browser's preferred language is Japanese, and in English otherwise. Select **日本語** or **EN** at the top to switch languages during playback. To choose the opening language, add `#lang=ja` or `#lang=en` to the end of the address. It needs the [Cubism SDK for Web](https://www.live2d.com/en/sdk/download/web/) zip or its extracted folder in your Downloads folder ([Installation](../README.en.md#2-download-the-cubism-sdk)). Without it, the agent does not ask for it during the work. When it hands over the model, it shows you the preview videos and images and tells you how to get the SDK.

## 4. Look at what you get

Look at these first, in this order.

0. **The viewer** (`work/review-01/viewer.html`). Open it with a double click, combine expressions with gestures or reactions, move the sliders, and look for anything that bothers you.
1. **The original next to the model before it moves** (`work/review-01/first/compare.png`). Does it look like the same person? Have the face, the hair ornaments or the patterns on the clothes changed?
2. **The face comparison** (`work/faces/`). The outline when the face turns left, right, up and down; the eyes closed; the mouth open.
3. **The video of every gesture** (`work/review-01/reel.mp4`). Is the elbow bent when waving? Do the shoulders and the body move too when the arm goes up? Are any fingers cut off? Does the hand shape change suddenly?
4. **The expression × gesture pairs** (`work/review-01/pairs/`). Every expression and every gesture appears at least once. To see all combinations, ask for "all pairs".

Read "what could not be checked" too. If breakage remains, the agent labels the result a "prototype".

## 5. Ask for fixes

Say briefly where and how you want it changed.

- "Lower the wave a little. Keep the expression as it is."
- "Hold the second glance a little longer in the double take."
- "In the finger heart, the thumb is hidden behind the index finger. Bring it to the front."
- "Let the shadow fall across the eyes a little earlier in the smile."
- "Make the hair sway a little weaker."
- "Raise the corners of the mouth a bit more in the smile."

After a fix, the agent previews again under the same conditions and shows you.

## 6. Use the model

The standard ZIP (`work/delivery/*-model.zip`) contains the Cubism runtime files (`.moc3`, `.model3.json`, textures, physics, expressions and gestures). The basic set uses these expression names and motion tags.

| Type | Names and tags |
|---|---|
| Expressions | `happy`, `surprise`, `thinking`, `sad`, `angry`, `excited` |
| Gestures | `wave`, `custom_present` (open-palm presentation), `point`, `custom_finger_heart` (finger heart) |
| Idle loops | `S` (speaking), `L` (listening) |

The agent also includes every one of the [6 facial expressions and 12 short reactions](../skills/image-to-live2d/references/reactions.md) your model supports. Use the `custom_eye_shadow` expression to keep the eyes in shadow. Use the `custom_shadow_smile` gesture to let the shadow fall and lift as the character smiles.

Supported [hand gestures](../skills/image-to-live2d/references/encore.md) also come with the model. Use `custom_peace` for a peace sign, `custom_think` for a finger at the chin and `fist_pump` for a fist pump. Choose `thumbs_up` for a smiling thumbs-up or `custom_thumbs_up_wink` for one with a wink.

You can request a nod (`nod`) or a head shake (`shake_head`) as extras.

## 7. Make a video with NoLang

You can ask your agent to make the video or make it yourself in the NoLang web app. In both cases, the agent keeps your original `*-model.zip` and exports a separate `*-nolang.zip`. If you start a new session, give the agent the original ZIP.

### Ask your agent to make the video

Install [NoLang Skill](https://no-lang.com/plugin?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d) and restart your agent. Ask it to register the character and describe the video you want.

> Register this character in NoLang and make a quiz video about the phases of the moon.

The first time you use NoLang Skill, sign in to NoLang in your browser and authorize the connection. Use `*-nolang.zip` to register the character. When the video is ready, open the playback link and check that the intended character appears from the first scene.

### Make the video in the web app

Ask your agent to export the model. You don't need NoLang Skill for this option.

> I want to use this character in NoLang. Export a ZIP for NoLang.

1. On your computer, open [NoLang’s character creation page](https://no-lang.com/char?utm_source=github&utm_medium=referral&utm_campaign=image-to-live2d). Under **My characters**, select **Add character**.
2. Select Live2D as the avatar format and upload `*-nolang.zip` without unzipping it.
3. Enter the character’s name, choose a voice and save the character.
4. When prompted to make your first video, enter a description of the video you want and submit it.

## 8. Rebuild it later

Keep the production data (`work/ready/project.json` and `work/run-01/build/` with the split parts and the PSD); do not throw it away. Outfit color changes, added gestures and small fixes are rebuilt from it. The model ZIP alone cannot be turned back into it.
