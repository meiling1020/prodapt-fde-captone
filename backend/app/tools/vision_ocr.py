"""Run the optional macOS Python OCR bridge in a bounded subprocess."""

import json
import sys


def main() -> None:
    # The parent verifies the fixture and sends only the cropped text region.
    import objc
    import Vision
    from Foundation import NSData

    raw = sys.stdin.buffer.read()
    with objc.autorelease_pool():
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        # Licence numbers are codes. Dictionary correction can alter their characters.
        request.setUsesLanguageCorrection_(False)
        request.setRecognitionLanguages_(["en-US"])
        image = NSData.dataWithBytes_length_(raw, len(raw))
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(image, {})
        ok, _ = handler.performRequests_error_([request], None)
        if not ok:
            raise SystemExit(1)
        lines = []
        for observation in request.results() or ():
            candidates = observation.topCandidates_(1)
            if candidates:
                value = candidates[0]
                lines.append({"text": value.string(), "confidence": value.confidence()})
        json.dump(lines, sys.stdout)


if __name__ == "__main__":
    main()
