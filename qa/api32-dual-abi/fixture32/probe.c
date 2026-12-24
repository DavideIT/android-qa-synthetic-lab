#include <stdint.h>
#include <jni.h>
JNIEXPORT jint JNICALL Java_org_synthetic_arm32probe_MainActivity_runProbe(JNIEnv *env, jclass type) {
    (void)env; (void)type;
#if defined(__arm__) && !defined(__aarch64__)
    volatile uint32_t value = 0x47513730u;
    return sizeof(void*) == 4 ? (jint)(value ^ 1u) : 0;
#else
    return 0; /* Any non-ARM32 build cannot pass Java's exact token. */
#endif
}
