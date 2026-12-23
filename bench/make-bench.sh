#!/usr/bin/env bash
# Builds the five benchmark clips with ffmpeg. Run from bench/.
set -euo pipefail
FF=${FFMPEG:-ffmpeg}

# 1. static 4 s
$FF -y -v error -f lavfi -i "testsrc2=size=320x180:rate=25:duration=4" \
    -pix_fmt yuv420p static.mp4

# 2. slow pan right 4 s
$FF -y -v error -f lavfi -i "testsrc2=size=640x180:rate=25:duration=4" \
    -vf "crop=320:180:x='(iw-ow)*t/4':y=0" -pix_fmt yuv420p pan-right.mp4

# 3. cut on beat: 9 colour segments x 0.5 s = 8 cuts at 120 bpm,
#    beep train on the same grid. (v1.4 select/setpts made a 0.32 s clip
#    with no measurable beat — the bench clip itself was broken.)
SEG=""
for c in red green blue yellow magenta cyan orange purple white; do
  SEG="$SEG -f lavfi -i color=$c:size=320x180:rate=20:duration=0.5"
done
$FF -y -v error $SEG \
    -f lavfi -i "sine=frequency=880:duration=4.5:sample_rate=16000" \
    -filter_complex "[0][1][2][3][4][5][6][7][8]concat=n=9:v=1:a=0[v];[9]volume='if(lt(mod(t\,0.5)\,0.09)\,0.5\,0.04)':eval=frame[a]" \
    -map "[v]" -map "[a]" -pix_fmt yuv420p cut-on-beat.mp4

# 4. english speech 4 s (synthetic, enough to trigger the labeler)
$FF -y -v error -f lavfi -i "testsrc2=size=320x180:rate=25:duration=4" \
    -f lavfi -i "flite=text='this is a test of the voice sense':voice=slt" \
    -shortest -pix_fmt yuv420p speech-english.mp4

# 5. flash card: 2 s black, 0.4 s text, 1.6 s black
$FF -y -v error -f lavfi -i "color=black:size=320x180:rate=25:duration=2" \
    -f lavfi -i "color=white:size=320x180:rate=25:duration=0.4" \
    -f lavfi -i "color=black:size=320x180:rate=25:duration=1.6" \
    -filter_complex "[0][1][2]concat=n=3:v=1:a=0,drawtext=text='HELLO':\
fontcolor=black:fontsize=48:x=(w-tw)/2:y=(h-th)/2:enable='between(t,2,2.4)'" \
    -pix_fmt yuv420p flash-card.mp4

echo "built: static.mp4 pan-right.mp4 cut-on-beat.mp4 speech-english.mp4 flash-card.mp4"
