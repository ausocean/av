/*
NAME
  avcc.go

DESCRIPTION
  avcc.go provides H.264 Annex B to AVCC (ISO/IEC 14496-15) conversion utilities.

AUTHOR
  Elliot Shine <elliot@ausocean.org>

LICENSE
  Copyright (C) 2026 the Australian Ocean Lab (AusOcean). All Rights Reserved.

  The Software and all intellectual property rights associated
  therewith, including but not limited to copyrights, trademarks,
  patents, and trade secrets, are and will remain the exclusive
  property of the Australian Ocean Lab (AusOcean).
*/

package h264

import (
	"bytes"
	"encoding/binary"
)

// SplitAnnexBNALUs splits an Annex B H.264 byte stream into individual NAL units,
// stripping 3-byte (0x000001) and 4-byte (0x00000001) start codes.
func SplitAnnexBNALUs(frame []byte) [][]byte {
	var nalus [][]byte
	// start marks the beginning of the current NALU payload (just after the
	// most recent start code). -1 means no start code has been seen yet.
	start := -1
	i := 0
	for i < len(frame) {
		// Check 4-byte start code (0x00000001) before 3-byte (0x000001) so the
		// extra leading zero byte is not left at the tail of the previous NALU.
		scLen := 0
		if i+3 < len(frame) && frame[i] == 0x00 && frame[i+1] == 0x00 && frame[i+2] == 0x00 && frame[i+3] == 0x01 {
			scLen = 4
		} else if i+2 < len(frame) && frame[i] == 0x00 && frame[i+1] == 0x00 && frame[i+2] == 0x01 {
			scLen = 3
		}
		if scLen > 0 {
			if start >= 0 && i > start {
				nalus = append(nalus, frame[start:i])
			}
			i += scLen
			start = i
			continue
		}
		i++
	}
	// Flush the final NALU after the last start code, or treat the whole buffer
	// as a single raw NALU if no Annex B start codes were present.
	if start >= 0 && start < len(frame) {
		nalus = append(nalus, frame[start:])
	} else if start < 0 && len(frame) > 0 {
		nalus = append(nalus, frame)
	}
	return nalus
}

// BuildAVCDecoderConfig builds an ISO/IEC 14496-15 AVCDecoderConfigurationRecord
// from the given SPS and PPS NAL units (without Annex B start codes).
//
// Layout:
//
//	[0]     configurationVersion = 1
//	[1]     AVCProfileIndication (SPS[1])
//	[2]     profile_compatibility (SPS[2])
//	[3]     AVCLevelIndication (SPS[3])
//	[4]     0b111111_11 (6 reserved 1-bits + lengthSizeMinusOne=3 -> 4-byte NALU lengths)
//	[5]     0b111_xxxxx (3 reserved 1-bits + numOfSequenceParameterSets)
//	[...]   for each SPS: uint16be(len) + SPS bytes
//	[...]   numOfPictureParameterSets (uint8)
//	[...]   for each PPS: uint16be(len) + PPS bytes
func BuildAVCDecoderConfig(spss, ppss [][]byte) []byte {
	// Extract profile, compatibility flags, and level from the first SPS.
	// Bytes 1..3 of an SPS NALU hold profile_idc, constraint_set flags, and level_idc.
	sps0 := spss[0]
	var profile, compat, level byte
	if len(sps0) >= 4 {
		profile = sps0[1]
		compat = sps0[2]
		level = sps0[3]
	}

	var buf bytes.Buffer
	buf.WriteByte(0x01)                      // configurationVersion
	buf.WriteByte(profile)                   // AVCProfileIndication
	buf.WriteByte(compat)                    // profile_compatibility
	buf.WriteByte(level)                     // AVCLevelIndication
	buf.WriteByte(0xff)                      // 6 reserved 1-bits + lengthSizeMinusOne (3 => 4-byte lengths)
	buf.WriteByte(0xe0 | byte(len(spss)&31)) // 3 reserved 1-bits + numOfSequenceParameterSets (5 bits)
	var lenBuf [2]byte
	for _, sps := range spss {
		binary.BigEndian.PutUint16(lenBuf[:], uint16(len(sps)))
		buf.Write(lenBuf[:])
		buf.Write(sps)
	}
	buf.WriteByte(byte(len(ppss))) // numOfPictureParameterSets
	for _, pps := range ppss {
		binary.BigEndian.PutUint16(lenBuf[:], uint16(len(pps)))
		buf.Write(lenBuf[:])
		buf.Write(pps)
	}
	return buf.Bytes()
}

// EncodeAVCCNALUs encodes NAL units in AVCC format, prefixing each NALU with
// its 4-byte big-endian byte length (matching lengthSizeMinusOne = 3 in
// BuildAVCDecoderConfig).
func EncodeAVCCNALUs(nalus [][]byte) []byte {
	total := 0
	for _, n := range nalus {
		total += 4 + len(n)
	}
	out := make([]byte, 0, total)
	var lenBuf [4]byte
	for _, n := range nalus {
		binary.BigEndian.PutUint32(lenBuf[:], uint32(len(n)))
		out = append(out, lenBuf[:]...)
		out = append(out, n...)
	}
	return out
}
