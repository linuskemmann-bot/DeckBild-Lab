/* Synthetic pass-through loader, separate from the actual FFX observer. */
#include <windows.h>
#include <wchar.h>
static HMODULE self;
BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID unused) {
    (void)unused;
    if (reason == DLL_PROCESS_ATTACH) self = h;
    return TRUE;
}
__declspec(dllexport) int fixture_value(void) {
    wchar_t path[MAX_PATH];
    DWORD n = GetModuleFileNameW(self,path,MAX_PATH);
    if (!n || n >= MAX_PATH) return -1;
    wchar_t *tail = wcsrchr(path,L'\\');
    if (!tail || (size_t)(tail-path)+32 >= MAX_PATH) return -2;
    wcscpy(tail+1,L"DeckBildNativeOriginal.dll");
    HMODULE h = LoadLibraryExW(path,NULL,LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!h) return -3;
    int (*value)(void) = (int (*)(void))GetProcAddress(h,"fixture_value");
    int v = value ? value() : -4;
    FreeLibrary(h);
    return v;
}
__declspec(dllexport) int fixture_observer(void) { return 29; }
