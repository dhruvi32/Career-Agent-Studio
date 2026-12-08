#include <limits.h>
#include <libgen.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <mach-o/dyld.h>

static int has_studio_files(const char *dir, char *out_launch_py, size_t out_sz) {
    if (!dir || dir[0] == '\0') return 0;
    char server_py[PATH_MAX];
    snprintf(out_launch_py, out_sz, "%s/launch_app.py", dir);
    snprintf(server_py, sizeof(server_py), "%s/server.py", dir);
    return access(out_launch_py, F_OK) == 0 && access(server_py, F_OK) == 0;
}

static void trim_trailing(char *s) {
    size_t len = strlen(s);
    while (len > 0 && (s[len - 1] == '\n' || s[len - 1] == '\r' || s[len - 1] == ' ')) {
        s[--len] = '\0';
    }
    while (len > 1 && s[len - 1] == '/') {
        s[--len] = '\0';
    }
}

static int resolve_repo_dir(const char *bundle_parent_dir, char *repo_dir, size_t repo_sz,
                            char *launch_py, size_t launch_sz) {
    if (has_studio_files(bundle_parent_dir, launch_py, launch_sz)) {
        snprintf(repo_dir, repo_sz, "%s", bundle_parent_dir);
        return 1;
    }

    const char *home = getenv("HOME");
    char config_file[PATH_MAX] = {0};

    // 1. Saved workspace path in ~/.career_agent_studio_path (created when moved to /Applications)
    if (home && home[0] != '\0') {
        snprintf(config_file, sizeof(config_file), "%s/.career_agent_studio_path", home);
        FILE *fp = fopen(config_file, "r");
        if (fp) {
            char saved[PATH_MAX] = {0};
            if (fgets(saved, sizeof(saved), fp) != NULL) {
                trim_trailing(saved);
                if (has_studio_files(saved, launch_py, launch_sz)) {
                    snprintf(repo_dir, repo_sz, "%s", saved);
                    fclose(fp);
                    return 1;
                }
            }
            fclose(fp);
        }

        // 2. Common folder locations under the user's HOME directory
        const char *rel_candidates[] = {
            "Career Agent Studio",
            "career-agent-shareable",
            "Documents/Career Agent Studio",
            "Documents/github/Career Agent Studio",
            "Documents/github/career-agent-shareable",
            "Desktop/Career Agent Studio",
            "Downloads/Career Agent Studio",
            "Downloads/career-agent-shareable"
        };
        for (size_t i = 0; i < sizeof(rel_candidates) / sizeof(rel_candidates[0]); i++) {
            char candidate[PATH_MAX];
            snprintf(candidate, sizeof(candidate), "%s/%s", home, rel_candidates[i]);
            if (has_studio_files(candidate, launch_py, launch_sz)) {
                snprintf(repo_dir, repo_sz, "%s", candidate);
                return 1;
            }
        }
    }

    // 3. Interactive macOS folder picker if installed standalone in /Applications
    FILE *pipe = popen(
        "osascript -e 'POSIX path of (choose folder with prompt "
        "\"Select your Career Agent Studio folder (containing launch_app.py):\")' 2>/dev/null",
        "r"
    );
    if (pipe) {
        char picked[PATH_MAX] = {0};
        if (fgets(picked, sizeof(picked), pipe) != NULL) {
            trim_trailing(picked);
            if (has_studio_files(picked, launch_py, launch_sz)) {
                snprintf(repo_dir, repo_sz, "%s", picked);
                if (config_file[0] != '\0') {
                    FILE *wfp = fopen(config_file, "w");
                    if (wfp) {
                        fprintf(wfp, "%s\n", picked);
                        fclose(wfp);
                    }
                }
                pclose(pipe);
                return 1;
            }
        }
        pclose(pipe);
    }

    return 0;
}

int main(int argc, char *argv[]) {
    char raw_exe[PATH_MAX];
    char resolved_exe[PATH_MAX];
    uint32_t size = sizeof(raw_exe);

    if (_NSGetExecutablePath(raw_exe, &size) != 0) {
        if (argc > 0 && realpath(argv[0], resolved_exe) == NULL) {
            snprintf(resolved_exe, sizeof(resolved_exe), "%s", argv[0]);
        }
    } else if (realpath(raw_exe, resolved_exe) == NULL) {
        snprintf(resolved_exe, sizeof(resolved_exe), "%s", raw_exe);
    }

    // Walk up 3 directories: .../Career Agent Studio.app/Contents/MacOS/launcher -> parent
    char tmp1[PATH_MAX], tmp2[PATH_MAX], tmp3[PATH_MAX], bundle_parent[PATH_MAX];
    char macos_dir[PATH_MAX], contents_dir[PATH_MAX];
    snprintf(macos_dir, sizeof(macos_dir), "%s", dirname(resolved_exe));
    snprintf(tmp1, sizeof(tmp1), "%s", macos_dir);
    snprintf(contents_dir, sizeof(contents_dir), "%s", dirname(tmp1));
    snprintf(tmp2, sizeof(tmp2), "%s", contents_dir);
    snprintf(tmp3, sizeof(tmp3), "%s", dirname(tmp2));
    snprintf(bundle_parent, sizeof(bundle_parent), "%s", dirname(tmp3));

    char repo_dir[PATH_MAX] = {0};
    char launch_py[PATH_MAX] = {0};
    char bundled_studio[PATH_MAX] = {0};
    snprintf(bundled_studio, sizeof(bundled_studio), "%s/Resources/studio", contents_dir);

    if (has_studio_files(bundled_studio, launch_py, sizeof(launch_py))) {
        snprintf(repo_dir, sizeof(repo_dir), "%s", bundled_studio);
        const char *home = getenv("HOME");
        if (home && home[0] != '\0' && !getenv("CAREER_AGENT_HOME")) {
            char app_support[PATH_MAX];
            snprintf(app_support, sizeof(app_support), "%s/Library/Application Support/Career Agent Studio", home);
            setenv("CAREER_AGENT_HOME", app_support, 1);
        }
    } else if (!resolve_repo_dir(bundle_parent, repo_dir, sizeof(repo_dir), launch_py, sizeof(launch_py))) {
        system("osascript -e 'display alert \"Career Agent Studio Folder Not Found\" "
               "message \"Please select the Career Agent Studio folder containing launch_app.py and server.py.\" as critical' 2>/dev/null");
        return 1;
    }

    chdir(repo_dir);

    const char *old_path = getenv("PATH");
    char new_path[4096];
    snprintf(new_path, sizeof(new_path),
             "/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin:%s",
             old_path ? old_path : "/usr/bin:/bin");
    setenv("PATH", new_path, 1);

    const char *py_candidates[] = {
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        "/usr/bin/python3",
        "python3"
    };
    const char *py_exec = "python3";
    for (int i = 0; i < 3; i++) {
        if (access(py_candidates[i], X_OK) == 0) {
            py_exec = py_candidates[i];
            break;
        }
    }

    char *const args[] = {(char *)py_exec, launch_py, "open", NULL};
    execvp(py_exec, args);
    return 1;
}
