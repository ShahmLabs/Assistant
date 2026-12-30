// Run each service in a named windowless process with an isolated Python runtime.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <Python.h>

#if defined(ALERT_API) || defined(ALERT_BRIDGE)
#define ALERT_HOST
#ifdef ALERT_API
#define ROLE L"api"
#else
#define ROLE L"bridge"
#endif
#elif defined(SPEECH)
#define SERVICE L"D:\\Projects\\ShahmLabs\\Assistant\\voice\\synthesize.py"
#elif defined(GATEWAY)
#define SERVICE L"D:\\Projects\\Assistant\\gateway.pyw"
#else
#define SERVICE L"D:\\Projects\\Assistant\\router.py"
#endif

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR args, int show)
{
    if (IsUserAnAdmin()) return 2;
    int check = wcscmp(args, L"--check") == 0;
    if (*args && !check) return 2;
    if (!LoadLibraryExW(L"C:\\Program Files\\Python313\\python313.dll", NULL,
                        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32)) return 3;

    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.write_bytecode = 0;
#ifdef ALERT_HOST
    wchar_t script[MAX_PATH];
    DWORD length = GetModuleFileNameW(NULL, script, MAX_PATH);
    if (!length || length >= MAX_PATH) return 4;
    wchar_t *name = wcsrchr(script, L'\\');
    if (!name || wcscpy_s(name + 1, MAX_PATH - (name + 1 - script), L"Start-Alerts.py")) return 4;
    wchar_t *argv[] = { script, ROLE, L"--check" };
    config.site_import = 0;
    PyStatus status = PyConfig_SetArgv(&config, check ? 3 : 2, argv);
    if (!PyStatus_Exception(status))
        status = PyConfig_SetString(&config, &config.executable, L"C:\\Program Files\\Python313\\pythonw.exe");
    if (!PyStatus_Exception(status))
        status = PyConfig_SetString(&config, &config.run_filename, script);
#else
#ifdef SPEECH
    const wchar_t *runtime = L"D:\\AI\\Assistant\\packages\\speech\\venv\\Scripts\\python.exe";
    const wchar_t *probe = L"import numpy, onnxruntime, soundfile, sherpa_onnx, kokoro_onnx\n";
#else
    const wchar_t *runtime = L"D:\\Projects\\LabMCP\\.venv\\Scripts\\pythonw.exe";
    const wchar_t *probe =
        L"import sys, pathlib, win32api, win32job, win32evtlog, win32ts, httpx, uvicorn, starlette\n"
        L"assert pathlib.Path(sys.prefix).samefile(r'D:\\Projects\\LabMCP\\.venv')\n"
        L"p = pathlib.Path(sys.argv[0]); compile(p.read_bytes(), str(p), 'exec')\n";
#endif
    wchar_t *argv[] = { SERVICE };
    PyStatus status = PyConfig_SetArgv(&config, 1, argv);
    if (!PyStatus_Exception(status))
        status = PyConfig_SetString(&config, &config.executable, runtime);
    if (!PyStatus_Exception(status)) {
        if (check)
            status = PyConfig_SetString(&config, &config.run_command, probe);
        else
            status = PyConfig_SetString(&config, &config.run_filename, SERVICE);
    }
#endif
    if (!PyStatus_Exception(status)) status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) return 4;
    return Py_RunMain();
}
