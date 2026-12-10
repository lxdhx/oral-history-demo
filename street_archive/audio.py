from io import BytesIO
import wave

from django.http import FileResponse, Http404


def audio_response(recording, segment=None):
    try:
        path = recording.audio_path
        if segment is None:
            return FileResponse(path.open('rb'), content_type='audio/wav')

        output = BytesIO()
        with wave.open(str(path), 'rb') as source:
            rate = source.getframerate()
            start = segment.start_ms * rate // 1000
            end = min(source.getnframes(), segment.end_ms * rate // 1000)
            if start >= end:
                raise Http404('录音片段暂不可用')
            source.setpos(start)
            frames = source.readframes(end - start)
            with wave.open(output, 'wb') as clip:
                clip.setparams(source.getparams())
                clip.writeframes(frames)
    except (OSError, wave.Error, EOFError, ValueError) as exc:
        raise Http404('录音暂不可用') from exc

    output.seek(0)
    return FileResponse(output, content_type='audio/wav')
