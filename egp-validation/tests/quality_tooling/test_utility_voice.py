"""Trusted voice utility SOURCE controls only; never calls Opus or audio IO."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def compact(text):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', text, flags=re.S))


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


HEADER = (
    'UtilityVoice(constUtilityVoice&)=delete;',
    'UtilityVoice(UtilityVoice&&)=delete;',
    'Countscounts_{};',
    'std::unique_ptr<OpusEncoder,EncoderDrop>encoder_;',
    'std::unique_ptr<OpusDecoder,DecoderDrop>decoder_;',
    'boolinitialized_=false,live_=false;',
    'std::array<opus_int16,480>input_{},output_{};',
    'std::array<unsignedchar,4000>packet_{};',
    'booltrial()noexcept;',
)
SOURCE = (
    'opus_encoder_destroy(p);++counts->encoder_released;',
    'opus_decoder_destroy(p);++counts->decoder_released;',
    'counts->release_order[counts->release_count++]=1;',
    'counts->release_order[counts->release_count++]=2;',
    'encoder_(nullptr,EncoderDrop{&counts_}),decoder_(nullptr,DecoderDrop{&counts_}){}',
    'UtilityVoice::~UtilityVoice(){release();}',
    'return{"egp_voice",{},[this]{returninitialize();},[this]{shutdown();}};',
    'voidUtilityVoice::release()noexcept{decoder_.reset();encoder_.reset();}',
    '++counts_.initialize;if(initialized_)returnfalse;initialized_=true;',
    'encoder_.reset(opus_encoder_create(48000,1,OPUS_APPLICATION_VOIP,&observation_.encoder_error));',
    'if(encoder_)++counts_.encoder_acquired;',
    'if(!encoder_||observation_.encoder_error!=OPUS_OK){release();returnfalse;}',
    'decoder_.reset(opus_decoder_create(48000,1,&observation_.decoder_error));',
    'if(decoder_)++counts_.decoder_acquired;',
    'if(!decoder_||observation_.decoder_error!=OPUS_OK){release();returnfalse;}',
    'live_=true;++counts_.started;returntrue;',
    'if(!live_)return;live_=false;++counts_.shutdown;release();',
    'if(!live_||observation_.attempted)returnfalse;observation_.attempted=true;',
    'for(inti=0;i<480;++i)input_[static_cast<std::size_t>(i)]=static_cast<opus_int16>(((i%17)-8)*256);',
    'observation_.encoded_bytes=opus_encode(encoder_.get(),input_.data(),480,packet_.data(),static_cast<opus_int32>(packet_.size()));',
    'if(observation_.encoded_bytes<=0||observation_.encoded_bytes>static_cast<opus_int32>(packet_.size()))returnfalse;',
    'observation_.decoded_samples=opus_decode(decoder_.get(),packet_.data(),observation_.encoded_bytes,output_.data(),480,0);',
    'returnobservation_.decoded_samples==480;',
)
CASE = (
    'if(!owner.empty()||owner.trial())returnfalse;',
    'Lifecyclelife({owner.registration()});',
    'if(!life.start()||life.state()!=Lifecycle::State::Running)returnfalse;',
    'if(!owner.trial())returnfalse;',
    'observed.encoder_error!=OPUS_OK||observed.decoder_error!=OPUS_OK',
    'observed.encoded_bytes<=0||observed.encoded_bytes>4000||observed.decoded_samples!=480',
    'if(owner.trial())returnfalse;',
    'if(life.state()!=Lifecycle::State::Stopped||!owner.empty()||owner.trial())returnfalse;',
    'normal=owner.counts();life.stop();',
    'Lifecyclelife({owner.registration(),{"after_voice",{"egp_voice"},[&]{++failed_start;returnfalse;},[&]{++failed_stop;}}});',
    'if(life.start()||life.state()!=Lifecycle::State::Failed)returnfalse;',
    'if(failed_start!=1||failed_stop!=0||!owner.empty()||owner.trial())returnfalse;',
    'failed_start!=1||failed_stop!=0||owner.observation().attempted',
)
COUNTS = ('c.initialize!=1', 'c.started!=1', 'c.shutdown!=1',
          'c.encoder_acquired!=1', 'c.decoder_acquired!=1',
          'c.encoder_released!=1', 'c.decoder_released!=1',
          'c.release_count!=2', 'c.release_order!=std::array<unsigned,2>{2,1}')


def contract(header, source, cases):
    h, s, c = map(compact, (header, source, cases))
    for text, rules in ((h, HEADER), (s, SOURCE), (c, CASE)):
        for rule in rules:
            need(rule in text, rule)
    for rule in COUNTS:
        need(c.count(rule) == 2, 'normal AND rollback counts: '+rule)
    need(h.index('Countscounts_{};') < h.index('std::unique_ptr<'), 'counts outlive deleters')
    need(s.index('opus_encoder_create(') < s.index('opus_decoder_create(') < s.index('live_=true;'), 'acquisition order')
    need(s.index('opus_encode(') < s.index('if(observation_.encoded_bytes<=0') < s.index('opus_decode('), 'own packet bounds before decode')
    for call in ('opus_encode(', 'opus_decode(', 'opus_encoder_destroy(', 'opus_decoder_destroy('):
        need(s.count(call) == 1, 'one direct '+call)
    need('#include"core/egp_world/utility_voice.h"' in c, 'actual owner include')
    need(c.count('UtilityVoiceowner;') == 2, 'independent owners')
    need(c.count('life.stop();') == 3, 'explicit and repeated stops')
    for forbidden in ('std::ifstream', 'fopen(', 'AudioServer', 'Wasmtime', 'WorkerSession',
                      'socket(', 'opus_decode_float(', 'std::sin(', 'std::thread'):
        need(forbidden not in h+s+c, 'outside numeric/lifecycle scope')


class UtilityVoiceSourceTests(unittest.TestCase):
    mutants = 0

    @classmethod
    def setUpClass(cls):
        base = ROOT / 'egp-engine/core/egp_world'
        cls.h = (base / 'utility_voice.h').read_text(encoding='utf-8-sig')
        cls.s = (base / 'utility_voice.cpp').read_text(encoding='utf-8-sig')
        cls.c = (ROOT / 'egp-validation/tests/native_world/utility_voice_cases.h').read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        print('VOICE_SOURCE_MUTANTS_REJECTED=' + str(cls.mutants), flush=True)

    def refused(self, field, old, new):
        original = compact(getattr(self, field))
        self.assertIn(old, original)
        args = dict(header=self.h, source=self.s, cases=self.c)
        args[{'h': 'header', 's': 'source', 'c': 'cases'}[field]] = original.replace(old, new, 1)
        with self.assertRaises(ValueError):
            contract(**args)
        type(self).mutants += 1

    def test_actual_owner_and_cases(self):
        contract(self.h, self.s, self.c)

    def test_header_ownership_and_fixed_buffers(self):
        for rule in HEADER:
            with self.subTest(rule=rule):
                self.refused('h', rule, '')

    def test_every_real_api_and_cleanup_rule(self):
        for rule in SOURCE:
            with self.subTest(rule=rule):
                self.refused('s', rule, '')

    def test_each_lifecycle_case_observation(self):
        for rule in CASE:
            with self.subTest(rule=rule):
                self.refused('c', rule, '')
        for rule in COUNTS:
            with self.subTest(rule=rule):
                self.refused('c', rule, 'false')

    def test_signed_sample_and_codec_path_changes(self):
        for old, new in [('for(inti=0;i<480;++i)', 'for(unsignedi=0;i<480;++i)'),
                         ('((i%17)-8)*256', '((i%17)-8)*257'),
                         ('observation_.encoded_bytes,output_.data(),480,0', '4000,output_.data(),480,0'),
                         ('packet_.data(),observation_.encoded_bytes', 'input_.data(),observation_.encoded_bytes')]:
            with self.subTest(old=old):
                self.refused('s', old, new)

    def test_default_subtree_excluded(self):
        graph = (ROOT / 'egp-engine/xmake/graph.lua').read_text(encoding='utf-8-sig')
        self.assertTrue(any(line.strip() == 'and not relative:find("^core/egp_world/")'
                            for line in graph.splitlines()))


if __name__ == '__main__':
    unittest.main()
