import json
import subprocess
import os
import time
import requests
from dotenv import load_dotenv
from fastapi import APIRouter

# --- 环境变量初始化：必须放在 service.* 导入之前 ---
# service/overview.py 在 import 时就读 os.getenv("GITHUB_TOKEN")，
# clomonitor-linter 子进程也从环境变量取 GITHUB_TOKEN，
# 参数文件里的键值必须先导出到 os.environ 才能被它们看到。

# 依次尝试：服务器部署路径 → 仓库根目录（本机开发用）
PARAM_FILE_CANDIDATES = [
    "/home/peter_insight_param.txt",
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "peter_insight_param.txt",
    ),
]


def _load_params(paths=PARAM_FILE_CANDIDATES):
    params = {}
    for path in paths:
        if not path or not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                params[key.strip()] = value.strip()
        break
    return params


_params = _load_params()
# setdefault：显式 export 的环境变量优先，参数文件不覆盖它
for _k, _v in _params.items():
    os.environ.setdefault(_k, _v)

# .env 存在则补充加载；load_dotenv 默认不覆盖已存在的环境变量
env_path = os.path.join(os.path.dirname(__file__), ".env")
load_dotenv(env_path)
print(f"[ENV] .env 路径: {env_path} (存在: {os.path.exists(env_path)})")

from service.activity import get_active_dates_and_times, get_activity_data  # noqa: E402
from service.clickhouse import ClickHouseClient  # noqa: E402
from service.contributor import get_contributor_data  # noqa: E402
from service.issue import get_issue_data, get_issue_resolution_duration  # noqa: E402
from service.overview import get_overview  # noqa: E402
from service.pr import get_code_frequency, get_pr_data  # noqa: E402

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
print(f"[ENV] GITHUB_TOKEN: {'已配置' if GITHUB_TOKEN else '未配置'}")

# ref: https://open-digger.cn/en/docs/user_docs/metrics/metrics_usage_guide
router = APIRouter(
    prefix="/api/insight",
    tags=["insight"],
    responses={404: {"description": "Not found"}},
)

# GitHub API 缓存：{url: {"data": data, "expire_time": expire_time}}
# 过期时间3天 = 3 * 24 * 60 * 60 = 259200 秒
GITHUB_API_CACHE_TTL = 3 * 24 * 60 * 60
github_api_cache = {}


# ClickHouse 客户端全局单例
ck_client = ClickHouseClient(
    host='clickhouse.open-digger.cn',
    port=int(os.getenv('CLICKHOUSE_PORT', 8123)),
    username=_params.get("CLICKHOUSE_USERNAME", ""),
    password=_params.get("CLICKHOUSE_PASSWORD", ""),
    database=_params.get("CLICKHOUSE_DATABASE", "")
)


@router.get("/issue/statistics")
def get_issue_insight(repo_name: str):
    try:
        result = get_issue_data(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/issue/resolution_duration")
def get_issue_resolution_duration_insight(repo_name: str):
    try:
        result = get_issue_resolution_duration(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/pr/statistics")
def get_pr_insight(repo_name: str):
    try:
        result = get_pr_data(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/contributor/statistics")
def get_contributor_insight(repo_name: str):
    try:
        result = get_contributor_data(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/pr/code_frequency")
def get_code_frequency_insight(repo_name: str):
    try:
        result = get_code_frequency(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/activity/statistics")
def get_activity_insight(repo_name: str):
    try:
        result = get_activity_data(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/activity/dates_and_times")
def get_active_dates_and_times_insight(repo_name: str):
    try:
        result = get_active_dates_and_times(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/overview")
def get_overview_data(repo_name: str):
    try:
        result = get_overview(repo_name)
        return {
            "success": True,
            "data": result,
        }

    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/ck/getData")
def getData(sql: str,reqType: str):
    try:
        data = ck_client.query(sql, reqType)
        print(f"reqType: {reqType}")
        print(f"data: {data[0] if len(data) > 0 else '空数据'}")
        return {
            "success": True,
            "data": data
        }
    except Exception as e:
        return json.dumps({"success": False, "message": str(e)})


@router.get("/clomonitor/lint")
def get_clomonitor_lint(gitUrl: str):
    try:
        # 配置参数
        # LINTER_EXECUTABLE = "/root/clomonitor/clomonitor-linter-nightly-musl"
        LINTER_EXECUTABLE = "clomonitor-linter"
        GIT_TOKEN = GITHUB_TOKEN
        if not GIT_TOKEN:
            return {
                "success": False,
                "message": "未配置GITHUB_TOKEN环境变量"
            }
        MODE = "mix"
        CHECK_SET = "ant-incubator"
        CLONE_BASE_DIR = "/root/clomonitor_tmp"
        GIT_TIMEOUT = 300  # 5分钟git clone超时
        LINTER_TIMEOUT = 300  # 5分钟linter超时
        gitTokenUrl = gitUrl.replace('.git', '').replace('https://', 'https://'+GIT_TOKEN+'@')
        # 从URL中提取仓库名称
        try:
            # 去掉 .git 后缀和 query 参数、fragment
            clean_url = gitUrl.replace('.git', '').split('?')[0].split('#')[0]

            # 解析出 owner/repo
            # 处理 https://github.com/owner/repo 格式
            path_parts = clean_url.replace('https://github.com/', '').split('/')
            if len(path_parts) >= 2:
                repo_name = path_parts[0] + '/' + path_parts[1]
            else:
                raise ValueError("无效的GitHub URL格式")
        except Exception as e:
            raise ValueError(f"URL解析失败: {str(e)}")

        # 创建目标路径
        print(f"仓库名称: {repo_name}")
        target_path = os.path.join(CLONE_BASE_DIR, repo_name)

        # 确保基础目录存在
        os.makedirs(CLONE_BASE_DIR, exist_ok=True)

        # 目录已存在且非空：跳过 git clone，直接用现有代码检测
        need_clone = not (os.path.isdir(target_path) and os.listdir(target_path))
        if not need_clone:
            print(f"目录已存在，跳过 git clone，直接检测: {target_path}")

        if need_clone:
            # git clone命令
            git_cmd = [
                "git",
                "clone",
                gitTokenUrl,
                target_path
            ]
            print(f"执行git clone命令: {' '.join(git_cmd)}")

            # 执行git clone
            # cwd 显式指定：git 默认继承服务进程的启动目录，
            # 启动目录被删（如重新部署代码）后会导致
            # "fatal: Unable to read current working directory"
            git_result = subprocess.run(
                git_cmd,
                capture_output=True,
                text=True,
                timeout=GIT_TIMEOUT,
                cwd=CLONE_BASE_DIR
            )

            if git_result.returncode != 0:
                return {
                    "success": False,
                    "message": f"Git clone失败，返回码: {git_result.returncode}",
                    "data": {
                        "stdout": git_result.stdout,
                        "stderr": git_result.stderr,
                        "return_code": git_result.returncode
                    }
                }

            # 检查clone的目标路径是否存在
            if not os.path.exists(target_path):
                return {
                    "success": False,
                    "message": "Git clone失败：目标目录不存在",
                    "data": {
                        "stdout": git_result.stdout,
                        "stderr": git_result.stderr,
                        "return_code": git_result.returncode,
                        "target_path": target_path
                    }
                }

            # 检查目标目录是否为空（可能clone了但没有文件）
            if not os.listdir(target_path):
                return {
                    "success": False,
                    "message": "Git clone失败：目标目录为空，仓库可能为空或clone不完整",
                    "data": {
                        "stdout": git_result.stdout,
                        "stderr": git_result.stderr,
                        "return_code": git_result.returncode,
                        "target_path": target_path
                    }
                }

        # 构造clomonitor命令
        linter_cmd = [
            LINTER_EXECUTABLE,
            "--mode", MODE,
            "--url", gitUrl,
            "--path", target_path,
            "--check-set", CHECK_SET,
            "--format", "json"
        ]
        print(f"执行clomonitor命令: {' '.join(linter_cmd)}")
        # 执行clomonitor命令（同 git：不依赖服务进程的启动目录）
        linter_result = subprocess.run(
            linter_cmd,
            capture_output=True,
            text=True,
            timeout=LINTER_TIMEOUT,
            cwd=CLONE_BASE_DIR
        )

        # 检查结果
        if linter_result.returncode == 0:
            return {
                "success": True,
                "data": {
                    "stdout": linter_result.stdout,
                    "stderr": linter_result.stderr,
                    "return_code": linter_result.returncode
                }
            }
        else:
            return {
                "success": False,
                "message": f"clomonitor命令执行失败，返回码: {linter_result.returncode}",
                "data": {
                    "stdout": linter_result.stdout,
                    "stderr": linter_result.stderr,
                    "return_code": linter_result.returncode
                }
            }

    except subprocess.TimeoutExpired as e:
        return {
            "success": False,
            "message": f"{'Git clone' if 'git' in str(e.cmd) else 'clomonitor'}超时（超过5分钟）"
        }
    except Exception as e:
        return {
            "success": False,
            "message": str(e)
        }


@router.get("/githubApiAdaptor")
def github_api_adaptor(url: str):
    """GitHub API 中转接口（带3天缓存）"""
    global github_api_cache

    # 检查缓存
    current_time = time.time()
    if url in github_api_cache:
        cache_entry = github_api_cache[url]
        if current_time < cache_entry["expire_time"]:
            print(f"[Cache] 命中缓存: {url}")
            return {
                "ok": True,
                "json": cache_entry["data"],
                "cached": True
            }
        else:
            # 缓存已过期，删除
            del github_api_cache[url]
            print(f"[Cache] 缓存已过期: {url}")

    try:
        # 获取 GitHub Token
        git_token = GITHUB_TOKEN
        if not git_token:
            return {
                "success": False,
                "message": "未配置GITHUB_TOKEN环境变量"
            }

        # 设置请求头
        headers = {
            "Authorization": f"Bearer {git_token}",
            "Accept": "application/json"
        }

        # 休眠200ms避免限流
        time.sleep(0.2)


        # 发起请求
        response = requests.get(url, headers=headers, timeout=30)

        if response.ok:
            data = response.json()

            # 存入缓存
            github_api_cache[url] = {
                "data": data,
                "expire_time": current_time + GITHUB_API_CACHE_TTL
            }
            print(f"[Cache] 已缓存: {url}, 过期时间: {GITHUB_API_CACHE_TTL}秒后")

            return {
                "ok": True,
                "json": data,
                "cached": False
            }
        elif response.status_code in (401, 403):
            # 降级处理：token认证失败或限流，使用匿名方式重新请求
            print(f"[Fallback] 认证失败/限流，尝试匿名请求: {url}")
            fallback_response = requests.get(url, timeout=30)

            if fallback_response.ok:
                data = fallback_response.json()
                print(f"[Fallback] 匿名请求成功")

                # 存入缓存
                github_api_cache[url] = {
                    "data": data,
                    "expire_time": current_time + GITHUB_API_CACHE_TTL
                }

                return {
                    "ok": True,
                    "json": data,
                    "cached": False,
                    "fallback": True
                }
            else:
                return {
                    "ok": False,
                    "message": f"GitHub API请求失败，降级匿名请求也失败，状态码: {fallback_response.status_code}",
                    "json": {
                        "status_code": fallback_response.status_code,
                        "text": fallback_response.text
                    }
                }
        else:
            return {
                "ok": False,
                "message": f"GitHub API请求失败，状态码: {response.status_code}",
                "json": {
                    "status_code": response.status_code,
                    "text": response.text
                }
            }

    except requests.RequestException as e:
        return {
            "ok": False,
            "message": f"请求异常: {str(e)}"
        }
    except Exception as e:
        return {
            "ok": False,
            "message": str(e)
        }


# 钉钉告警速率限制：{name: last_send_timestamp}
# 1小时 = 3600 秒
DINGTALK_RATE_LIMIT_SECONDS = 3600
dingtalk_last_send = {}


@router.get("/dingtalk/sendMuse")
def send_dingtalk_muse(name: str):
    try:
        # 速率限制：同一个 name 一小时内只能发一条
        current_time = time.time()
        if name in dingtalk_last_send:
            elapsed = current_time - dingtalk_last_send[name]
            if elapsed < DINGTALK_RATE_LIMIT_SECONDS:
                remaining = int(DINGTALK_RATE_LIMIT_SECONDS - elapsed)
                return {
                    "success": False,
                    "message": f"速率限制：{name} 一小时内只能发送一条，请 {remaining} 秒后重试"
                }

        webhook = "https://oapi.dingtalk.com/robot/send?access_token=b01aba0130c9bf61693dc782c68a72da3c6d9c7a2ee5784c79b87789682d3581"
        payload = {
            "msgtype": "text",
            "text": {
                "content": f"警告,{name} 模块获取数据失败"
            },
            "at": {
                "atMobiles": ["15616037864"],
                "isAtAll": False
            }
        }
        resp = requests.post(webhook, json=payload, timeout=10)
        if resp.ok:
            dingtalk_last_send[name] = current_time
        return {
            "success": resp.ok,
            "status_code": resp.status_code,
            "data": resp.json() if resp.ok else resp.text
        }
    except Exception as e:
        return {
            "success": False,
            "message": str(e)
        }