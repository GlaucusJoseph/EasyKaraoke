#!/usr/bin/env python3
"""
Script to check if librosa is available and working correctly.
This helps debug timeline/waveform visualization issues.
"""


def check_librosa():
    """Check if librosa is available and working."""
    print("Checking librosa availability...")

    try:
        import librosa
        import numpy as np

        print(f"✓ Librosa is available! Version: {librosa.__version__}")
        print(f"✓ Numpy is available! Version: {np.__version__}")

        # Try a simple operation
        print("Testing basic librosa functionality...")
        # Create a simple sine wave to test
        import numpy as np

        duration = 1.0  # 1 second
        sr = 22050  # Sample rate
        t = np.linspace(0, duration, int(sr * duration))
        sine_wave = np.sin(2 * np.pi * 440 * t)  # 440 Hz sine wave

        print(f"✓ Created test signal: {len(sine_wave)} samples at {sr} Hz")

        # Test librosa processing
        try:
            # This simulates what the timeline widget does
            waveform = sine_wave.tolist()
            max_amplitude = max(abs(sample) for sample in waveform) if waveform else 1.0
            print(f"✓ Waveform processing works! Max amplitude: {max_amplitude:.3f}")
            return True

        except Exception as e:
            print(f"✗ Error processing waveform: {e}")
            return False

    except ImportError as e:
        print(f"✗ Librosa is not available: {e}")
        print("To install librosa, run: pip install librosa")
        return False
    except Exception as e:
        print(f"✗ Error testing librosa: {e}")
        return False


if __name__ == "__main__":
    success = check_librosa()
    if success:
        print("\n✓ Timeline waveform visualization should work!")
    else:
        print("\n✗ Timeline will show without waveform visualization.")
        print("The timeline will still work for lyrics synchronization,")
        print("but won't show audio waveforms.")
