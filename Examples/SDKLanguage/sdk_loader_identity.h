#ifndef AEROSPATIAL_SDK_LOADER_IDENTITY
#define AEROSPATIAL_SDK_LOADER_IDENTITY
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
/* Independent POSIX loader check, no SDK linkage. */
static inline int sdk_symbol_is_installed(void *address,const char *expected) {
    Dl_info info;
    if(!address || !dladdr(address,&info) || !info.dli_fname) return 0;
    char *actual=realpath(info.dli_fname,NULL);
    char *wanted=realpath(expected,NULL);
    const int valid=actual && wanted && !strcmp(actual,wanted);
    free(actual); free(wanted);
    return valid;
}
#endif
