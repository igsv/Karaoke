/* Karaokê da Galera — executável Windows sem console.
 *
 * Stub nativo mínimo (WinMain, subsistema WINDOWS): nunca abre cmd.
 * Ele só localiza a própria pasta e sobe o launcher de verdade com o
 * Python embutido SEM console:
 *     python\pythonw.exe launcher.py [argumentos repassados]
 * pythonw.exe é a variante GUI do Python — também não abre console.
 * Se algo faltar, mostra uma caixinha de erro (MessageBox), nunca cmd.
 *
 * Compilado sem CRT (só kernel32/user32) para gerar no Linux com
 * clang + lld-link; ver construir_exe.py. © 2026 Igor Gabriel de Souza Vieira
 */
typedef unsigned short wchar_t;
typedef unsigned long DWORD;
typedef unsigned short WORD;
typedef int BOOL;
typedef void *HANDLE;
typedef void *HINSTANCE;
typedef wchar_t *LPWSTR;
typedef const wchar_t *LPCWSTR;
typedef char *LPSTR;

#define WINAPI __stdcall
#define TRUE 1
#define FALSE 0
#define MAX_PATH_W 32768
#define CREATE_NO_WINDOW 0x08000000
#define MB_OK 0x00000000
#define MB_ICONERROR 0x00000010

typedef struct {
    DWORD cb;
    LPWSTR lpReserved;
    LPWSTR lpDesktop;
    LPWSTR lpTitle;
    DWORD dwX, dwY, dwXSize, dwYSize;
    DWORD dwXCountChars, dwYCountChars;
    DWORD dwFillAttribute;
    DWORD dwFlags;
    WORD wShowWindow;
    WORD cbReserved2;
    unsigned char *lpReserved2;
    HANDLE hStdInput, hStdOutput, hStdError;
} STARTUPINFOW;

typedef struct {
    HANDLE hProcess;
    HANDLE hThread;
    DWORD dwProcessId;
    DWORD dwThreadId;
} PROCESS_INFORMATION;

__declspec(dllimport) DWORD WINAPI GetModuleFileNameW(HINSTANCE, LPWSTR, DWORD);
__declspec(dllimport) LPWSTR WINAPI GetCommandLineW(void);
__declspec(dllimport) BOOL WINAPI CreateProcessW(
    LPCWSTR, LPWSTR, void *, void *, BOOL, DWORD, void *, LPCWSTR,
    STARTUPINFOW *, PROCESS_INFORMATION *);
__declspec(dllimport) DWORD WINAPI GetFileAttributesW(LPCWSTR);
__declspec(dllimport) int WINAPI MessageBoxW(void *, LPCWSTR, LPCWSTR, unsigned int);
__declspec(dllimport) void WINAPI ExitProcess(unsigned int);
__declspec(dllimport) BOOL WINAPI CloseHandle(HANDLE);

static int tamanho(const wchar_t *s) {
    int n = 0;
    while (s[n]) n++;
    return n;
}

static void copiar(wchar_t *destino, const wchar_t *origem) {
    while (*origem) *destino++ = *origem++;
    *destino = 0;
}

static void juntar(wchar_t *destino, const wchar_t *a, const wchar_t *b) {
    copiar(destino, a);
    copiar(destino + tamanho(destino), b);
}

static BOOL existe(const wchar_t *caminho) {
    return GetFileAttributesW(caminho) != (DWORD)-1;
}

/* Argumentos depois do nome do programa, como vieram na linha de comando. */
static const wchar_t *argumentos(void) {
    const wchar_t *p = GetCommandLineW();
    if (!p) return L"";
    if (*p == L'"') {
        p++;
        while (*p && *p != L'"') p++;
        if (*p) p++;
    } else {
        while (*p && *p != L' ' && *p != L'\t') p++;
    }
    while (*p == L' ' || *p == L'\t') p++;
    return p;
}

int WINAPI WinMain(HINSTANCE instancia, HINSTANCE anterior,
                   LPSTR linha, int mostrar) {
    (void)instancia; (void)anterior; (void)linha; (void)mostrar;
    static wchar_t exe[MAX_PATH_W];
    static wchar_t pasta[MAX_PATH_W];
    static wchar_t pythonw[MAX_PATH_W];
    static wchar_t comando[MAX_PATH_W * 2];

    DWORD n = GetModuleFileNameW(0, exe, MAX_PATH_W);
    if (n == 0 || n >= MAX_PATH_W) {
        MessageBoxW(0, L"Não consegui descobrir a pasta do Karaokê da Galera.",
                    L"Karaokê da Galera", MB_OK | MB_ICONERROR);
        ExitProcess(1);
    }
    copiar(pasta, exe);
    int i = tamanho(pasta) - 1;
    while (i > 0 && pasta[i] != L'\\' && pasta[i] != L'/') i--;
    pasta[i] = 0; /* pasta do .exe, sem a barra final */

    /* O .exe pode estar na raiz da instalação (python\\ ao lado) ou
     * dentro de jogo\\ (atualização pelo launcher antigo: python\\ fica
     * na pasta mãe). Procura nos dois lugares, sem mandar baixar de novo. */
    static wchar_t raiz[MAX_PATH_W];
    static wchar_t launcher[MAX_PATH_W];
    copiar(raiz, pasta);
    juntar(pythonw, raiz, L"\\python\\pythonw.exe");
    juntar(launcher, raiz, L"\\launcher.py");
    if (!existe(pythonw) || !existe(launcher)) {
        copiar(raiz, pasta);
        int j = tamanho(raiz) - 1;
        while (j > 0 && raiz[j] != L'\\' && raiz[j] != L'/') j--;
        raiz[j] = 0; /* pasta mãe */
        juntar(pythonw, raiz, L"\\python\\pythonw.exe");
        juntar(launcher, raiz, L"\\launcher.py");
    }
    /* Prefere jogo\\launcher.py: é o que a atualização troca; o da
     * raiz pode estar velho se a migração falhou um dia. O launcher
     * detecta que está em jogo\\ e usa a pasta mãe como raiz. */
    {
        static wchar_t launcher_jogo[MAX_PATH_W];
        juntar(launcher_jogo, raiz, L"\\jogo\\launcher.py");
        if (existe(launcher_jogo)) copiar(launcher, launcher_jogo);
    }
    if (!existe(pythonw) || !existe(launcher)) {
        MessageBoxW(0,
            L"Faltou o Python embutido (python\\pythonw.exe).\n\n"
            L"Abra o Karaokê da Galera.exe que fica junto da pasta python\\, "
            L"sem apagar nenhuma pasta.",
            L"Karaokê da Galera", MB_OK | MB_ICONERROR);
        ExitProcess(1);
    }

    /* "…\python\pythonw.exe" "…\launcher.py" [args] */
    wchar_t *p = comando;
    *p++ = L'"';
    copiar(p, pythonw); p += tamanho(p);
    *p++ = L'"'; *p++ = L' '; *p++ = L'"';
    copiar(p, launcher); p += tamanho(p);
    *p++ = L'"';
    const wchar_t *args = argumentos();
    if (*args) {
        *p++ = L' ';
        copiar(p, args);
    }

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    for (unsigned k = 0; k < sizeof(si); k++) ((unsigned char *)&si)[k] = 0;
    for (unsigned k = 0; k < sizeof(pi); k++) ((unsigned char *)&pi)[k] = 0;
    si.cb = sizeof(si);

    if (!CreateProcessW(pythonw, comando, 0, 0, FALSE, CREATE_NO_WINDOW,
                        0, raiz, &si, &pi)) {
        MessageBoxW(0,
            L"Não consegui abrir o Karaokê da Galera.\n\n"
            L"Confira se a pasta foi extraída por completo e tente de novo.",
            L"Karaokê da Galera", MB_OK | MB_ICONERROR);
        ExitProcess(1);
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    ExitProcess(0);
    return 0;
}
