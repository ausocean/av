/*
NAME
  encoder.go

DESCRIPTION
  See Readme.md

AUTHOR
  Dan Kortschak <dan@ausocean.org>
  Saxon Nelson-Milton <saxon@ausocean.org>

LICENSE
  Copyright (C) 2024 the Australian Ocean Lab (AusOcean). All Rights Reserved.

  The Software and all intellectual property rights associated
  therewith, including but not limited to copyrights, trademarks,
  patents, and trade secrets, are and will remain the exclusive
  property of the Australian Ocean Lab (AusOcean).
*/

package flv

import (
	"io"
	"time"

	"github.com/ausocean/av/codec/h264"
)

const (
	inputChanLength  = 500
	outputChanLength = 500
	videoHeaderSize  = 16
	audioHeaderSize  = 2 // The size of the audio header in bytes.
	sampleRate44Khz  = 3 // The sound rate value for 44Khz sample rate.
	cscPacket        = 0 // The packet type for a CSC packet.
	dataPacket       = 1 // the packet type for a raw aac packet.
)

// Data representing silent audio (required for youtube)
var (
	dummyCSC = []byte{
		0x12, 0x08, 0x56, 0xe5, 0x00,
	}

	dummyDataPacket = []byte{
		0xdc, 0x00, 0x4c, 0x61, 0x76, 0x63, 0x35, 0x38,
		0x2e, 0x36, 0x2e, 0x31, 0x30, 0x32, 0x00, 0x02, 0x30,
		0x40, 0x0e,
	}
)

// Encoder provides properties required for the generation of flv video
// from raw video data
type Encoder struct {
	dst             io.WriteCloser
	fps             int
	start           time.Time
	stereoAudio     bool
	audioConfigSent bool
	dummyAudio      bool
}

// NewEncoder retuns a new FLV encoder.
// The video and audio parameters are unused and are only there to retain compatibility.
func NewEncoder(dst io.WriteCloser, video, audio bool, fps int) (*Encoder, error) {
	e := Encoder{
		dst:             dst,
		fps:             fps,
		stereoAudio:     true,
		audioConfigSent: false,
		dummyAudio:      true,
	}
	return &e, nil
}

// getNextTimestamp generates and returns the next timestamp based on current time
func (e *Encoder) getNextTimestamp() (timestamp uint32) {
	if e.start.IsZero() {
		e.start = time.Now()
		return 0
	}
	return uint32(time.Now().Sub(e.start).Seconds() * float64(1000))
}

// SetDummyAudio disables or enables the sending of dummy audio frames at the same time as video frames.
// After this function is called, a new audio config must be sent in the first WriteAudio operation.
func (e *Encoder) SetDummyAudio(enabled bool) {
	e.dummyAudio = enabled
	e.audioConfigSent = false
}

// http://www.itu.int/rec/dologin_pub.asp?lang=e&id=T-REC-H.264-200305-S!!PDF-E&type=items
// Table 7-1 NAL unit type codes
const (
	nonIdrPic   = 1
	idrPic      = 5
	suppEnhInf  = 6
	seqParamSet = 7
	paramSet    = 8
)

// Write takes raw h264 (Annex B) and encodes into FLV (AVCC), then
// writes to the encoder's io.Writer destination.
// It implements the io.Writer interface.
func (e *Encoder) Write(videoFrame []byte) (int, error) {
	var totalWritten int

	if e.start.IsZero() {
		// This is the first frame, so write the PreviousTagSize0.
		//
		// See https://download.macromedia.com/f4v/video_file_format_spec_v10_1.pdf
		// section E.3.
		var zero [4]byte
		written, err := e.dst.Write(zero[:])
		totalWritten += written
		if err != nil {
			return totalWritten, err
		}
	}
	timeStamp := e.getNextTimestamp()

	// Classify NALUs in this access unit so we can emit an AVC sequence header
	// (AVCDecoderConfigurationRecord) when SPS/PPS are present and AVCC-framed
	// NALUs for video slices or standalone non-parameter NALUs.
	nalus := h264.SplitAnnexBNALUs(videoFrame)
	var spss, ppss [][]byte
	var hasVCL, hasIDR bool
	for _, n := range nalus {
		switch n[0] & 0x1f {
		case seqParamSet:
			spss = append(spss, n)
		case paramSet:
			ppss = append(ppss, n)
		case idrPic:
			hasVCL = true
			hasIDR = true
		case nonIdrPic:
			hasVCL = true
		}
	}

	writeVideoTag := func(frameType, packetType byte, payload []byte) error {
		tag := VideoTag{
			TagType:           uint8(VideoTagType),
			DataSize:          uint32(len(payload)) + DataHeaderLength,
			Timestamp:         timeStamp,
			TimestampExtended: NoTimestampExtension,
			FrameType:         frameType,
			Codec:             H264,
			PacketType:        packetType,
			CompositionTime:   0,
			Data:              payload,
			PrevTagSize:       uint32(videoHeaderSize + len(payload)),
		}
		written, err := e.dst.Write(tag.Bytes())
		totalWritten += written
		return err
	}

	// FLV/RTMP requires AVC sequence headers (AVCPacketType=0) to carry
	// KeyFrameType (0x17) and an AVCDecoderConfigurationRecord payload.
	if len(spss) > 0 && len(ppss) > 0 {
		if err := writeVideoTag(KeyFrameType, SequenceHeader, h264.BuildAVCDecoderConfig(spss, ppss)); err != nil {
			return totalWritten, err
		}
	}

	// Emit an AVCNALU tag (AVCPacketType=1) with 4-byte length-prefixed NALUs
	// if the frame contains coded video slices (VCL) or if it did not already
	// produce a complete SPS+PPS sequence header.
	if hasVCL || (len(spss) == 0 || len(ppss) == 0) && len(nalus) > 0 {
		frameType := byte(InterFrameType)
		if hasIDR {
			frameType = KeyFrameType
		}
		if err := writeVideoTag(frameType, AVCNALU, h264.EncodeAVCCNALUs(nalus)); err != nil {
			return totalWritten, err
		}
	}

	// Do we need to send some dummy audio as well?
	if e.dummyAudio {
		// Do we need to send an audio specific config first?
		if !e.audioConfigSent {
			written, err := e.WriteAudio(dummyCSC)
			totalWritten += written
			if err != nil {
				return totalWritten, err
			}
			e.audioConfigSent = true
		}
		written, err := e.WriteAudio(dummyDataPacket)
		totalWritten += written
		if err != nil {
			return totalWritten, err
		}
	}

	return totalWritten, nil
}

// WriteAudio takes raw aac and encodes into flv, then
// writes to the encoders io.Writer destination.
func (e *Encoder) WriteAudio(audioFrame []byte) (int, error) {
	var totalWritten int = 0

	if e.start.IsZero() {
		// This is the first frame, so write the PreviousTagSize0.
		//
		// See https://download.macromedia.com/f4v/video_file_format_spec_v10_1.pdf
		// section E.3.
		var zero [4]byte
		written, err := e.dst.Write(zero[:])
		totalWritten += written
		if err != nil {
			return totalWritten, err
		}
	}
	timeStamp := e.getNextTimestamp()
	packetType := dataPacket
	// If we haven't sent the audio config yet, then this frame must be the config.
	if !e.audioConfigSent {
		packetType = cscPacket
		e.audioConfigSent = true
	}
	tag := AudioTag{
		TagType:           uint8(AudioTagType),
		DataSize:          uint32(len(audioFrame)) + audioHeaderSize,
		Timestamp:         timeStamp,
		TimestampExtended: NoTimestampExtension,
		SoundFormat:       AACAudioFormat,
		SoundRate:         sampleRate44Khz,
		SoundSize:         true,
		SoundType:         e.stereoAudio,
		PacketType:        uint8(packetType),
		Data:              audioFrame,
		PrevTagSize:       uint32(len(audioFrame)) + audioHeaderSize + 11,
	}
	written, err := e.dst.Write(tag.Bytes())
	totalWritten += written
	if err != nil {
		return totalWritten, err
	}

	return totalWritten, nil
}

// Close will close the encoder destination.
func (e *Encoder) Close() error {
	return e.dst.Close()
}
