import os
import time
from typing import Any
from urllib.parse import unquote

import requests
from fastmcp import FastMCP

BLD_BASE_URL = "https://apis.data.go.kr/1613000/BldRgstHubService"
VWORLD_NED_BASE_URL = "https://api.vworld.kr/ned/data"
RETRY_STATUSES = {502, 503, 504}


def _safe_request_get(
    url: str,
    params: dict[str, Any],
    timeout: int = 20,
    proxies: dict[str, str] | None = None,
    max_attempts: int = 3,
) -> tuple[requests.Response | None, str | None]:
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        try:
            resp = requests.get(url, params=params, timeout=timeout, proxies=proxies)
            if resp.status_code in RETRY_STATUSES and attempt < max_attempts:
                time.sleep(0.8 * attempt)
                continue
            if resp.status_code >= 400:
                return None, f"HTTP {resp.status_code} 오류 (URL 및 인증키는 보안상 생략됨)"
            return resp, None
        except requests.Timeout:
            last_error = "응답 시간 초과(Timeout)"
        except requests.ConnectionError:
            last_error = "원격 서버 연결 종료 또는 차단(ConnectionError)"
        except requests.RequestException as exc:
            last_error = f"요청 예외({type(exc).__name__})"
        if attempt < max_attempts:
            time.sleep(0.8 * attempt)
    return None, last_error


def _call_bld_api(
    operation: str,
    sigungu_cd: str,
    bjdong_cd: str,
    plat_gb_cd: str = "0",
    bun: str = "",
    ji: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    raw_key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not raw_key:
        return {"error": "DATA_GO_KR_API_KEY 환경 변수가 설정되지 않았습니다."}

    params: dict[str, Any] = {
        "serviceKey": unquote(raw_key),
        "sigunguCd": str(sigungu_cd).strip().zfill(5),
        "bjdongCd": str(bjdong_cd).strip().zfill(5),
        "platGbCd": str(plat_gb_cd).strip(),
        "numOfRows": max(1, min(int(num_of_rows), 100)),
        "pageNo": max(1, int(page_no)),
        "_type": "json",
    }
    if str(bun).strip():
        params["bun"] = str(bun).strip().zfill(4)
    if str(ji).strip():
        params["ji"] = str(ji).strip().zfill(4)

    resp, err = _safe_request_get(f"{BLD_BASE_URL}/{operation}", params)
    if err or resp is None:
        return {"error": f"건축물대장 API 요청 실패: {err}"}

    try:
        return resp.json()
    except ValueError:
        return {
            "error": "JSON이 아닌 응답(XML 오류 등)이 반환되었습니다.",
            "status_code": resp.status_code,
            "raw_text": resp.text[:1000],
        }


def _call_vworld_ned(
    operation: str,
    pnu: str,
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    api_key = os.environ.get("VWORLD_API_KEY", "").strip()
    if not api_key:
        return {"error": "VWORLD_API_KEY 환경 변수가 설정되지 않았습니다."}

    params: dict[str, Any] = {
        "key": api_key,
        "pnu": pnu,
        "format": "json",
        "numOfRows": max(1, min(int(num_of_rows), 1000)),
        "pageNo": max(1, int(page_no)),
    }
    domain = os.environ.get("VWORLD_DOMAIN", "").strip()
    if domain:
        params["domain"] = domain

    proxy_url = os.environ.get("VWORLD_PROXY_URL", "").strip()
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None

    resp, err = _safe_request_get(
        f"{VWORLD_NED_BASE_URL}/{operation}",
        params,
        proxies=proxies,
        max_attempts=2,
    )
    if err or resp is None:
        return {"error": f"브이월드 API 요청 실패: {err} (해외 클라우드 IP 차단 여부 확인 필요)"}

    try:
        return resp.json()
    except ValueError:
        return {
            "error": "JSON이 아닌 응답(XML 오류 등)이 반환되었습니다.",
            "status_code": resp.status_code,
            "raw_text": resp.text[:1000],
        }
