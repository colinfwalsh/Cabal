// The usual output of a Mac. The system's own unit follows the user when they plug in headphones, and turns
// 48 kHz into what the device wants.
#include "speakers.h"

#include <AudioToolbox/AudioToolbox.h>
#include <stdlib.h>

typedef struct {
    AudioComponentInstance unit;
    CabalOutput *output;
} Device;

static OSStatus wants_samples(void *given, AudioUnitRenderActionFlags *flags, const AudioTimeStamp *at,
                              UInt32 bus, UInt32 frames, AudioBufferList *into) {
    (void)flags, (void)at, (void)bus;
    Device *d = given;
    if (into->mNumberBuffers != 1 || !into->mBuffers[0].mData || into->mBuffers[0].mDataByteSize < frames * 8) {
        return kAudio_ParamError;
    }
    cabal_output_fill(d->output, into->mBuffers[0].mData, frames);
    return noErr;
}

void *cabal_device_open(CabalOutput *output) {
    AudioComponentDescription usual = {
        .componentType = kAudioUnitType_Output,
        .componentSubType = kAudioUnitSubType_DefaultOutput,
        .componentManufacturer = kAudioUnitManufacturer_Apple,
    };
    AudioComponent component = AudioComponentFindNext(NULL, &usual);
    if (!component) {
        cabal_output_failed("this Mac has no sound output", 0);
        return NULL;
    }
    Device *d = calloc(1, sizeof *d);
    if (!d) {
        cabal_output_failed("there is no memory for the sound output", 0);
        return NULL;
    }
    d->output = output;
    OSStatus status = AudioComponentInstanceNew(component, &d->unit);
    if (status) {
        cabal_output_failed("macOS didn't open its sound output", status);
        free(d);
        return NULL;
    }
    AudioStreamBasicDescription format = {
        .mSampleRate = 48000,
        .mFormatID = kAudioFormatLinearPCM,
        .mFormatFlags = kAudioFormatFlagsNativeFloatPacked,
        .mBytesPerPacket = 8,
        .mFramesPerPacket = 1,
        .mBytesPerFrame = 8,
        .mChannelsPerFrame = 2,
        .mBitsPerChannel = 32,
    };
    AURenderCallbackStruct callback = {wants_samples, d};
    status = AudioUnitSetProperty(d->unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &format, sizeof format);
    if (!status) {
        status = AudioUnitSetProperty(d->unit, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &callback, sizeof callback);
    }
    if (!status) status = AudioUnitInitialize(d->unit);
    if (status) {
        cabal_output_failed("the sound output takes no stereo at 48 kHz, or no output is connected", status);
        AudioComponentInstanceDispose(d->unit);
        free(d);
        return NULL;
    }
    return d;
}

int cabal_device_start(void *device) {
    Device *d = device;
    OSStatus status = AudioOutputUnitStart(d->unit);
    if (status) cabal_output_failed("macOS didn't start its sound output", status);
    return status == noErr;
}

void cabal_device_close(void *device) {
    Device *d = device;
    AudioOutputUnitStop(d->unit);
    AudioUnitUninitialize(d->unit);
    AudioComponentInstanceDispose(d->unit);
    free(d);
}
