"""Grades rendered frames and joins them with the music.

    python film.py FRAMES_DIR MUSIC.wav OUT_DIR

Writes bloom.mp4 and its cover picture, poster.jpg. Nothing is replaced unless every step worked.
"""
import os
import subprocess
import sys

import cv2

from grade import grade, load

FPS, TOTAL, SIZE, POSTER = 24, 576, (1280, 720), 440

if len(sys.argv) != 4:
    sys.exit(__doc__)
folder, music, out = sys.argv[1:]
frames = [os.path.join(folder, f'{n:04d}.exr') for n in range(TOTAL)]
missing = [f for f in [*frames, music] if not os.path.exists(f)]
if missing:
    sys.exit(f'{len(missing)} files are missing, starting with {missing[0]}')

part = os.path.join(out, 'bloom.part.mp4')
# H.264 at 720p with 8-bit colour: the kind of video nearly every computer has a dedicated decoder for.
ffmpeg = subprocess.Popen([
    'ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{SIZE[0]}x{SIZE[1]}', '-r', str(FPS), '-i', '-', '-i', music,
    '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-profile:v', 'high', '-level', '3.1', '-preset', 'slow',
    '-crf', '19', '-maxrate', '5M', '-bufsize', '10M', '-g', str(FPS * 2), '-aq-mode', '3',
    '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
    '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', part], stdin=subprocess.PIPE)
try:
    for number, frame in enumerate(frames):
        picture = grade(load(frame), number, TOTAL, FPS, SIZE)
        ffmpeg.stdin.write(picture.tobytes())
        if number == POSTER:
            poster = picture
    ffmpeg.stdin.close()
    if ffmpeg.wait():
        sys.exit('ffmpeg could not make the video')
except BaseException:
    ffmpeg.kill()
    ffmpeg.wait()
    if os.path.exists(part):
        os.remove(part)
    raise
os.replace(part, os.path.join(out, 'bloom.mp4'))
cv2.imwrite(os.path.join(out, 'poster.jpg'), poster, [cv2.IMWRITE_JPEG_QUALITY, 88])
