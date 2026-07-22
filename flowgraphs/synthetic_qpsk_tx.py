#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Synthetic 15 MSymbol/s QPSK Transmitter
# Author: OpenAI Codex
# Description: 15 MSymbol/s QPSK with RRC shaping, simulated Doppler, and AWGN
# GNU Radio version: 3.10.12.0

from gnuradio import analog
from gnuradio import blocks
from gnuradio import digital
from gnuradio import filter
from gnuradio.filter import firdes
from gnuradio import gr
from gnuradio.fft import window
import sys
import signal
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
import satellites
import threading




class synthetic_qpsk_tx(gr.top_block):

    def __init__(self):
        gr.top_block.__init__(self, "Synthetic 15 MSymbol/s QPSK Transmitter", catch_exceptions=True)
        self.flowgraph_started = threading.Event()

        ##################################################
        # Variables
        ##################################################
        self.symb_rate = symb_rate = 15e6
        self.samp_rate = samp_rate = 25e6
        self.interpolation = interpolation = 5
        self.duration = duration = 0.2
        self.decimation = decimation = 3

        ##################################################
        # Blocks
        ##################################################

        self.symbol_source = blocks.vector_source_b([0, 1, 3, 2, 0, 3, 1, 2, 2, 1, 0, 3, 1, 1, 2, 0, 3, 0, 2, 3, 1, 0, 0, 2, 3, 2, 1, 3, 0, 1, 2, 3, 3, 0, 1, 2, 0, 2, 1, 3, 2, 0, 3, 1, 1, 3, 0, 2, 3, 2, 2, 1, 0, 3, 1, 0, 2, 1, 3, 0, 3, 2, 1], True, 1, [])
        self.signal_plus_noise = blocks.add_vcc(1)
        self.sample_limit = blocks.head(gr.sizeof_gr_complex*1, (int(samp_rate*duration)))
        self.rrc_resampler = filter.rational_resampler_ccf(
                interpolation=interpolation,
                decimation=decimation,
                taps=firdes.root_raised_cosine(interpolation, symb_rate*interpolation, symb_rate, 0.7, 55),
                fractional_bw=0)
        self.qpsk_mapper = digital.chunks_to_symbols_bc([0.70710678+0.70710678j, -0.70710678+0.70710678j, -0.70710678-0.70710678j, 0.70710678-0.70710678j], 1)
        self.iq_file_sink = blocks.file_sink(gr.sizeof_short*1, 'data/synthetic_iq.s16', False)
        self.iq_file_sink.set_unbuffered(False)
        self.gaussian_noise = analog.fastnoise_source_c(analog.GR_GAUSSIAN, 0.02, 2026, 8192)
        self.doppler_simulator = satellites.doppler_correction('data/doppler_simulation.txt', samp_rate, 0, "")
        self.complex_to_ishort = blocks.complex_to_interleaved_short(False,100.0)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.complex_to_ishort, 0), (self.iq_file_sink, 0))
        self.connect((self.doppler_simulator, 0), (self.signal_plus_noise, 0))
        self.connect((self.gaussian_noise, 0), (self.signal_plus_noise, 1))
        self.connect((self.qpsk_mapper, 0), (self.rrc_resampler, 0))
        self.connect((self.rrc_resampler, 0), (self.doppler_simulator, 0))
        self.connect((self.sample_limit, 0), (self.complex_to_ishort, 0))
        self.connect((self.signal_plus_noise, 0), (self.sample_limit, 0))
        self.connect((self.symbol_source, 0), (self.qpsk_mapper, 0))


    def get_symb_rate(self):
        return self.symb_rate

    def set_symb_rate(self, symb_rate):
        self.symb_rate = symb_rate
        self.rrc_resampler.set_taps(firdes.root_raised_cosine(self.interpolation, self.symb_rate*self.interpolation, self.symb_rate, 0.7, 55))

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.sample_limit.set_length((int(self.samp_rate*self.duration)))

    def get_interpolation(self):
        return self.interpolation

    def set_interpolation(self, interpolation):
        self.interpolation = interpolation
        self.rrc_resampler.set_taps(firdes.root_raised_cosine(self.interpolation, self.symb_rate*self.interpolation, self.symb_rate, 0.7, 55))

    def get_duration(self):
        return self.duration

    def set_duration(self, duration):
        self.duration = duration
        self.sample_limit.set_length((int(self.samp_rate*self.duration)))

    def get_decimation(self):
        return self.decimation

    def set_decimation(self, decimation):
        self.decimation = decimation




def main(top_block_cls=synthetic_qpsk_tx, options=None):
    tb = top_block_cls()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    tb.start()
    tb.flowgraph_started.set()

    tb.wait()


if __name__ == '__main__':
    main()
