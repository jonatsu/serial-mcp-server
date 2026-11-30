"""Tests for serial_mcp_server.port.pacing — pacing estimates."""

from __future__ import annotations

import pytest

from serial_mcp_server.port.pacing import NO_PACING, Pacing, frame_bits, wire_seconds


class TestWireTime:
    @pytest.mark.parametrize(
        ("bytesize", "parity", "stopbits", "bits"),
        [(8, "N", 1, 10), (7, "E", 1, 10), (8, "E", 2, 12), (8, "N", 1.5, 10.5), (5, "O", 1, 8)],
    )
    def test_a_frame_counts_start_data_parity_and_stop_bits(self, bytesize, parity, stopbits, bits):
        assert frame_bits(bytesize, parity, stopbits) == bits

    def test_wire_time_uses_the_frame_size(self):
        assert wire_seconds(960, 9600, frame_bits(8, "E", 2)) == pytest.approx(1.2)


class TestPacingEstimate:
    @pytest.mark.parametrize(
        ("pacing", "size", "seconds"),
        [
            (NO_PACING, 1000, 0.0),
            (Pacing(inter_char_delay_ms=8), 7500, 60.0),
            (Pacing(chunk_size=4, chunk_delay_ms=10), 10, 0.03),
            (Pacing(chunk_size=4, chunk_delay_ms=10), 0, 0.0),
        ],
    )
    def test_estimate_is_segments_times_delay(self, pacing, size, seconds):
        assert pacing.estimated_seconds(size) == pytest.approx(seconds)

    def test_character_pacing_is_chunk_pacing_of_one(self):
        pacing = Pacing(inter_char_delay_ms=8)
        assert (pacing.segment_size, pacing.segment_delay_ms) == (1, 8)
