#include <stdint.h>
#include <jni.h>
JNIEXPORT jint JNICALL Java_org_synthetic_arm64probe_MainActivity_runProbe(JNIEnv *env, jclass type) {
    (void)env; (void)type;
#if defined(__aarch64__) && !defined(__arm__)
    volatile uint32_t value = 0x47513635u;
    return sizeof(void*) == 8 ? (jint)(value ^ 1u) : 0;
#else
    return 0; /* Any non-ARM64 build cannot pass Java's exact token. */
#endif
}
