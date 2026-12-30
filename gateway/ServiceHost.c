// Run the existing service inside its own windowless process, using the LabMCP virtual environment.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <Python.h>

#ifdef GATEWAY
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
    wchar_t *argv[] = { SERVICE };
    PyStatus status = PyConfig_SetArgv(&config, 1, argv);
    if (!PyStatus_Exception(status))
        status = PyConfig_SetString(&config, &config.executable, L"D:\\Projects\\LabMCP\\.venv\\Scripts\\pythonw.exe");
    if (!PyStatus_Exception(status)) {
        if (check)
            status = PyConfig_SetString(&config, &config.run_command,
                L"import sys, pathlib, win32api, win32job, win32evtlog, win32ts, httpx, uvicorn, starlette\n"
                L"assert pathlib.Path(sys.prefix).samefile(r'D:\\Projects\\LabMCP\\.venv')\n"
                L"p = pathlib.Path(sys.argv[0]); compile(p.read_bytes(), str(p), 'exec')\n");
        else
            status = PyConfig_SetString(&config, &config.run_filename, SERVICE);
    }
    if (!PyStatus_Exception(status)) status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) return 4;
    return Py_RunMain();
}
