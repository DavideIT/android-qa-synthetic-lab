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

#include <stddef.h>
#include <dlfcn.h>
#include <vulkan/vulkan.h>
// Query the actual translated process loader without enabling or changing Vulkan.
// Only known absence is a pass, not an arbitrary initialization error.
JNIEXPORT jint JNICALL Java_org_synthetic_arm32probe_MainActivity_vulkanAbsence(JNIEnv *env, jclass type) {
    (void)env; (void)type;
    void *lib = dlopen("libvulkan.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return 1;
    PFN_vkGetInstanceProcAddr get = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vkGetInstanceProcAddr");
    if (!get) { dlclose(lib); return -1; }
    PFN_vkCreateInstance create = (PFN_vkCreateInstance)get(VK_NULL_HANDLE,"vkCreateInstance");
    if (!create) { dlclose(lib); return -2; }
    VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.apiVersion=VK_API_VERSION_1_0};
    VkInstanceCreateInfo ci={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&app};
    VkInstance instance=VK_NULL_HANDLE;
    VkResult r=create(&ci,NULL,&instance);
    if (r==VK_ERROR_INCOMPATIBLE_DRIVER) {dlclose(lib);return 2;}
    if (r!=VK_SUCCESS || instance==VK_NULL_HANDLE) {dlclose(lib);return -3;}
    PFN_vkEnumeratePhysicalDevices enumerate=(PFN_vkEnumeratePhysicalDevices)get(instance,"vkEnumeratePhysicalDevices");
    PFN_vkDestroyInstance destroy=(PFN_vkDestroyInstance)get(instance,"vkDestroyInstance");
    uint32_t count=0;
    int result=-4;
    if (enumerate && destroy) {
        VkResult v=enumerate(instance,&count,NULL);
        if(v==VK_SUCCESS && count==0)result=3;
        else if(v==VK_SUCCESS && count>0)result=-5;
    }
    if(destroy)destroy(instance,NULL);
    dlclose(lib);return result;
}
