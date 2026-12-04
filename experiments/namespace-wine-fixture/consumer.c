/* Synthetic PE consumer. Explicit absolute sibling path, no global DLL override. */
#include <windows.h>
#include <wchar.h>
#include <stdio.h>
#include <string.h>
int main(int argc,char **argv) {
    if (argc != 2 || (strcmp(argv[1],"stock") && strcmp(argv[1],"private"))) return 10;
    int private_view = !strcmp(argv[1],"private");
    wchar_t path[MAX_PATH];
    DWORD n=GetModuleFileNameW(NULL,path,MAX_PATH);
    if (!n || n >= MAX_PATH) return 11;
    wchar_t *tail=wcsrchr(path,L'\\');
    if (!tail || (size_t)(tail-path)+40 >= MAX_PATH) return 12;
    wcscpy(tail+1,L"amd_fidelityfx_loader_dx12.dll");
    HMODULE h=LoadLibraryExW(path,NULL,LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!h) return 13;
    int (*value)(void)=(int(*)(void))GetProcAddress(h,"fixture_value");
    int (*observer)(void)=(int(*)(void))GetProcAddress(h,"fixture_observer");
    if (!value || value()!=17) return 14;
    if (private_view ? (!observer || observer()!=29) : observer!=NULL) return 15;
    if (private_view) {
        wcscpy(tail+1,L".deckbild-native-session");
        HANDLE f=CreateFileW(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
        if (f==INVALID_HANDLE_VALUE) return 16;
        DWORD written=0;
        BOOL ok=WriteFile(f,"fixture",7,&written,NULL);
        CloseHandle(f);
        if (!ok || written!=7) return 17;
    }
    FreeLibrary(h);
    puts(private_view?"windows_private_forwarding_passed":"windows_stock_loading_passed");
    return 0;
}
