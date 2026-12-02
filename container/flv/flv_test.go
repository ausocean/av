/*
NAME
  flv_test.go

DESCRIPTION
  flv_test.go provides testing for functionality provided in flv.go.

AUTHORS
  Saxon A. Nelson-Milton <saxon@ausocean.org>

LICENSE
  Copyright (C) 2024 the Australian Ocean Lab (AusOcean). All Rights Reserved.

  The Software and all intellectual property rights associated
  therewith, including but not limited to copyrights, trademarks,
  patents, and trade secrets, are and will remain the exclusive
  property of the Australian Ocean Lab (AusOcean).
*/

package flv

import (
	"bytes"
	"encoding/hex"
	"testing"
)

// TestVideoTagBytes checks that we can correctly get a []byte representation
// of a VideoTag using VideoTag.Bytes().
func TestVideoTagBytes(t *testing.T) {
	tests := []struct {
		tag      VideoTag
		expected []byte
	}{
		{
			tag: VideoTag{
				TagType:           VideoTagType,
				DataSize:          12,
				Timestamp:         1234,
				TimestampExtended: 56,
				FrameType:         KeyFrameType,
				Codec:             H264,
				PacketType:        AVCNALU,
				CompositionTime:   0,
				Data:              []byte{0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07},
			},
			expected: []byte{
				0x09,             // TagType.
				0x00, 0x00, 0x0c, // DataSize.
				0x00, 0x04, 0xd2, // Timestamp.
				0x38,             // TimestampExtended.
				0x00, 0x00, 0x00, // StreamID. (always 0)
				0x17,             // FrameType=0001, Codec=0111
				0x01,             // PacketType.
				0x00, 0x00, 0x00, // CompositionTime
				0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, // VideoData.
				0x00, 0x00, 0x00, 0x00, // previousTagSize.
			},
		},
	}

	for testNum, test := range tests {
		got := test.tag.Bytes()
		if !bytes.Equal(got, test.expected) {
			t.Errorf("did not get expected result for test: %v.\n Got: %v\n Want: %v\n", testNum, got, test.expected)
		}
	}
}

// TestAudioTagBytes checks that we can correctly get a []byte representation of
// an AudioTag using AudioTag.Bytes().
func TestAudioTagBytes(t *testing.T) {
	tests := []struct {
		tag      AudioTag
		expected []byte
	}{
		{
			tag: AudioTag{
				TagType:           AudioTagType,
				DataSize:          9,
				Timestamp:         1234,
				TimestampExtended: 56,
				SoundFormat:       AACAudioFormat,
				SoundRate:         3,
				SoundSize:         true,
				SoundType:         true,
				PacketType:        1,
				Data:              []byte{0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07},
			},
			expected: []byte{
				0x08,             // TagType.
				0x00, 0x00, 0x09, // DataSize.
				0x00, 0x04, 0xd2, // Timestamp.
				0x38,             // TimestampExtended.
				0x00, 0x00, 0x00, // StreamID. (always 0)
				0xaf,                                     // SoundFormat=1010,SoundRate=11,SoundSize=1,SoundType=1
				0x01,                                     // PacketType = dataPacket
				0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, // AudioData.
				0x00, 0x00, 0x00, 0x00, // previousTagSize.
			},
		},
	}

	for testNum, test := range tests {
		got := test.tag.Bytes()
		if !bytes.Equal(got, test.expected) {
			t.Errorf("did not get expected result for test: %v.\n Got: %v\n Want: %v\n", testNum, got, test.expected)
		}
	}
}

type nopWriteCloser struct {
	bytes.Buffer
}

func (nopWriteCloser) Close() error { return nil }

// TestEncoderAVCC verifies that Annex B H.264 frames are encoded as AVCC
// (AVCDecoderConfigurationRecord for sequence headers with KeyFrameType 0x17,
// and 4-byte length-prefixed NALUs for video frames).
func TestEncoderAVCC(t *testing.T) {
	// Real AUD + SPS + PPS captured from the test H.264 stream.
	audSpsPps, err := hex.DecodeString("0000000109f00000000127640028ac2b403c0113f2c200000300020000030079c540004c4b0000bebcdef700f1226a0000000128ee025cb0")
	if err != nil {
		t.Fatal(err)
	}
	// Expected AVCDecoderConfigurationRecord matching ffmpeg_rtmp.pcapng.
	wantConfig, err := hex.DecodeString("01640028ffe1002527640028ac2b403c0113f2c200000300020000030079c540004c4b0000bebcdef700f1226a01000528ee025cb0")
	if err != nil {
		t.Fatal(err)
	}

	var buf nopWriteCloser
	enc, err := NewEncoder(&buf, true, false, 25)
	if err != nil {
		t.Fatal(err)
	}
	enc.SetDummyAudio(false)

	if _, err := enc.Write(audSpsPps); err != nil {
		t.Fatalf("Write(sequence header) failed: %v", err)
	}

	got := buf.Bytes()
	// First 4 bytes are PreviousTagSize0 (0x00000000), then 11-byte FLV tag header,
	// then 5-byte AVC video header, then AVCDecoderConfigurationRecord, then 4-byte PrevTagSize.
	if len(got) < 4+11+5+len(wantConfig)+4 {
		t.Fatalf("output too short: %d bytes", len(got))
	}
	tag := got[4:]
	if tag[11] != 0x17 {
		t.Errorf("sequence header FrameType|Codec = 0x%02x, want 0x17", tag[11])
	}
	if tag[12] != 0x00 {
		t.Errorf("sequence header PacketType = 0x%02x, want 0x00", tag[12])
	}
	gotConfig := tag[16 : len(tag)-4]
	if !bytes.Equal(gotConfig, wantConfig) {
		t.Errorf("AVCDecoderConfigurationRecord mismatch:\n got:  %x\n want: %x", gotConfig, wantConfig)
	}

	// Next, write a keyframe (AUD + IDR) and an inter-frame (3-byte start code non-IDR).
	buf.Reset()
	idrFrame := []byte{0x00, 0x00, 0x00, 0x01, 0x09, 0xf0, 0x00, 0x00, 0x00, 0x01, 0x25, 0x88, 0x80}
	if _, err := enc.Write(idrFrame); err != nil {
		t.Fatalf("Write(IDR) failed: %v", err)
	}
	idrTag := buf.Bytes()
	if idrTag[11] != 0x17 || idrTag[12] != 0x01 {
		t.Errorf("IDR header = (0x%02x, 0x%02x), want (0x17, 0x01)", idrTag[11], idrTag[12])
	}
	wantIDR := []byte{0x00, 0x00, 0x00, 0x02, 0x09, 0xf0, 0x00, 0x00, 0x00, 0x03, 0x25, 0x88, 0x80}
	if gotIDR := idrTag[16 : len(idrTag)-4]; !bytes.Equal(gotIDR, wantIDR) {
		t.Errorf("IDR AVCC payload = %x, want %x", gotIDR, wantIDR)
	}

	buf.Reset()
	pFrame := []byte{0x00, 0x00, 0x01, 0x21, 0x9a, 0x02}
	if _, err := enc.Write(pFrame); err != nil {
		t.Fatalf("Write(P-frame) failed: %v", err)
	}
	pTag := buf.Bytes()
	if pTag[11] != 0x27 || pTag[12] != 0x01 {
		t.Errorf("P-frame header = (0x%02x, 0x%02x), want (0x27, 0x01)", pTag[11], pTag[12])
	}
	wantP := []byte{0x00, 0x00, 0x00, 0x03, 0x21, 0x9a, 0x02}
	if gotP := pTag[16 : len(pTag)-4]; !bytes.Equal(gotP, wantP) {
		t.Errorf("P-frame AVCC payload = %x, want %x", gotP, wantP)
	}
}
