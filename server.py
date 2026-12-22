import os
import time
from typing import Any
from urllib.parse import unquote

import requests
from fastmcp import FastMCP

BLD_BASE_URL = "https://apis.data.go.kr/1613000/BldRgstHubService"
VWORLD_NED_BASE_URL = "https://api.vworld.kr/ned/data"
RETRY_STATUSES = {502, 503, 504}

mcp = FastMCP("building-ledger-mcp")


def _redact_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    redacted = text.replace(secret, "***")
    decoded = unquote(secret)
    if decoded:
        redacted = redacted.replace(decoded, "***")
    return redacted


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

    resp, err = _safe_request_get(f"{BLD_BASE_URL}/{operation}", params, max_attempts=3)
    if err or resp is None:
        return {"error": f"건축물대장 API 요청 실패: {err}"}

    try:
        return resp.json()
    except ValueError:
        return {
            "error": "JSON이 아닌 원본 응답(XML 오류 등)이 반환되었습니다.",
            "status_code": resp.status_code,
            "raw_text": _redact_secret(resp.text[:1000], raw_key),
        }


def _build_pnu(
    sigungu_cd: str = "",
    bjdong_cd: str = "",
    ledger_type: str = "1",
    bun: str = "",
    ji: str = "0",
    pnu: str = "",
) -> tuple[str | None, str | None]:
    direct_pnu = str(pnu).strip()
    if direct_pnu:
        if 8 <= len(direct_pnu) <= 19 and direct_pnu.isdigit():
            return direct_pnu, None
        return None, "pnu는 숫자 8~19자리여야 합니다. (단일 필지 조회는 19자리: 법정동코드10 + 대장구분1 + 본번4 + 부번4)"

    sgg = str(sigungu_cd).strip().zfill(5)
    bjd = str(bjdong_cd).strip().zfill(5)
    ltype = str(ledger_type).strip()
    raw_bun = str(bun).strip()
    raw_ji = str(ji).strip()

    if not (len(sgg) == 5 and sgg.isdigit() and len(bjd) == 5 and bjd.isdigit()):
        return None, "sigungu_cd(5자리)와 bjdong_cd(5자리)를 숫자로 입력하거나 pnu를 직접 입력하세요."
    if not (raw_bun and raw_bun.isdigit() and len(raw_bun) <= 4):
        return None, "bun(본번)은 1~4자리 숫자로 입력하거나 pnu를 직접 입력하세요."
    if raw_ji and not (raw_ji.isdigit() and len(raw_ji) <= 4):
        return None, "ji(부번)는 1~4자리 숫자여야 합니다."
    if ltype not in {"1", "2", "8", "9"}:
        return None, "ledger_type은 1(토지대장), 2(임야대장), 8(폐쇄토지대장), 9(폐쇄임야대장) 중 하나여야 합니다."

    main_no = raw_bun.zfill(4)
    sub_no = raw_ji.zfill(4) if raw_ji else "0000"
    return f"{sgg}{bjd}{ltype}{main_no}{sub_no}", None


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
            "error": "JSON이 아닌 원본 응답(XML 오류 등)이 반환되었습니다.",
            "status_code": resp.status_code,
            "raw_text": _redact_secret(resp.text[:1000], api_key),
        }


@mcp.tool()
def get_building_title_info(
    sigungu_cd: str,
    bjdong_cd: str,
    plat_gb_cd: str = "0",
    bun: str = "",
    ji: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """건축HUB 건축물대장 표제부(getBrTitleInfo)를 조회합니다.

    sigungu_cd: 시군구코드 5자리 (예: 11680)
    bjdong_cd: 법정동코드 5자리 (예: 10300)
    plat_gb_cd: 대지구분코드 (0: 대지, 1: 산, 2: 블록)
    bun: 본번 (생략 가능, 숫자 입력 시 4자리 자동 변환)
    ji: 부번 (생략 가능, 숫자 입력 시 4자리 자동 변환)
    """
    return _call_bld_api(
        "getBrTitleInfo",
        sigungu_cd,
        bjdong_cd,
        plat_gb_cd,
        bun,
        ji,
        num_of_rows,
        page_no,
    )


@mcp.tool()
def get_building_recap_title_info(
    sigungu_cd: str,
    bjdong_cd: str,
    plat_gb_cd: str = "0",
    bun: str = "",
    ji: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """건축HUB 건축물대장 총괄표제부(getBrRecapTitleInfo)를 조회합니다."""
    return _call_bld_api(
        "getBrRecapTitleInfo",
        sigungu_cd,
        bjdong_cd,
        plat_gb_cd,
        bun,
        ji,
        num_of_rows,
        page_no,
    )


@mcp.tool()
def get_building_floor_info(
    sigungu_cd: str,
    bjdong_cd: str,
    plat_gb_cd: str = "0",
    bun: str = "",
    ji: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """건축HUB 건축물대장 층별개요(getBrFlrOulnInfo)를 조회합니다."""
    return _call_bld_api(
        "getBrFlrOulnInfo",
        sigungu_cd,
        bjdong_cd,
        plat_gb_cd,
        bun,
        ji,
        num_of_rows,
        page_no,
    )


@mcp.tool()
def get_building_basis_info(
    sigungu_cd: str,
    bjdong_cd: str,
    plat_gb_cd: str = "0",
    bun: str = "",
    ji: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """건축HUB 건축물대장 기본개요(getBrBasisOulnInfo)를 조회합니다."""
    return _call_bld_api(
        "getBrBasisOulnInfo",
        sigungu_cd,
        bjdong_cd,
        plat_gb_cd,
        bun,
        ji,
        num_of_rows,
        page_no,
    )


@mcp.tool()
def get_building_expos_area_info(
    sigungu_cd: str,
    bjdong_cd: str,
    plat_gb_cd: str = "0",
    bun: str = "",
    ji: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """건축HUB 건축물대장 전유공용면적(getBrExposPubuseAreaInfo)을 조회합니다."""
    return _call_bld_api(
        "getBrExposPubuseAreaInfo",
        sigungu_cd,
        bjdong_cd,
        plat_gb_cd,
        bun,
        ji,
        num_of_rows,
        page_no,
    )


@mcp.tool()
def get_land_forest_ledger(
    sigungu_cd: str = "",
    bjdong_cd: str = "",
    ledger_type: str = "1",
    bun: str = "",
    ji: str = "0",
    pnu: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """브이월드 국가중점데이터(NED) 토지임야목록조회(ladfrlList)를 호출합니다.

    ledger_type: 대장구분코드 (1: 토지대장, 2: 임야대장, 8: 폐쇄토지대장, 9: 폐쇄임야대장)
    pnu: 19자리 필지고유번호 직접 입력 시 우선 적용 (일부 지역 단위 8~18자리 허용)
    """
    resolved_pnu, err = _build_pnu(sigungu_cd, bjdong_cd, ledger_type, bun, ji, pnu)
    if err or not resolved_pnu:
        return {"error": err}
    return _call_vworld_ned("ladfrlList", resolved_pnu, num_of_rows, page_no)


@mcp.tool()
def get_land_use_attr(
    sigungu_cd: str = "",
    bjdong_cd: str = "",
    ledger_type: str = "1",
    bun: str = "",
    ji: str = "0",
    pnu: str = "",
    num_of_rows: int = 20,
    page_no: int = 1,
) -> dict[str, Any]:
    """브이월드 국가중점데이터(NED) 용도지역지구 및 토지이용계획 속성조회(getLandUseAttr)를 호출합니다."""
    resolved_pnu, err = _build_pnu(sigungu_cd, bjdong_cd, ledger_type, bun, ji, pnu)
    if err or not resolved_pnu:
        return {"error": err}
    return _call_vworld_ned("getLandUseAttr", resolved_pnu, num_of_rows, page_no)


@mcp.tool()
def get_indvd_land_price_attr(
    sigungu_cd: str = "",
    bjdong_cd: str = "",
    ledger_type: str = "1",
    bun: str = "",
    ji: str = "0",
    pnu: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """브이월드 국가중점데이터(NED) 개별공시지가 속성조회(getIndvdLandPriceAttr)를 호출합니다."""
    resolved_pnu, err = _build_pnu(sigungu_cd, bjdong_cd, ledger_type, bun, ji, pnu)
    if err or not resolved_pnu:
        return {"error": err}
    return _call_vworld_ned("getIndvdLandPriceAttr", resolved_pnu, num_of_rows, page_no)


@mcp.tool()
def get_land_grade_list(
    sigungu_cd: str = "",
    bjdong_cd: str = "",
    ledger_type: str = "1",
    bun: str = "",
    ji: str = "0",
    pnu: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """브이월드 국가중점데이터(NED) 토지등급목록조회(ladgrdList)를 호출합니다."""
    resolved_pnu, err = _build_pnu(sigungu_cd, bjdong_cd, ledger_type, bun, ji, pnu)
    if err or not resolved_pnu:
        return {"error": err}
    return _call_vworld_ned("ladgrdList", resolved_pnu, num_of_rows, page_no)


@mcp.tool()
def get_land_right_reg_list(
    sigungu_cd: str = "",
    bjdong_cd: str = "",
    ledger_type: str = "1",
    bun: str = "",
    ji: str = "0",
    pnu: str = "",
    num_of_rows: int = 10,
    page_no: int = 1,
) -> dict[str, Any]:
    """브이월드 국가중점데이터(NED) 대지권등록목록조회(ldaregList)를 호출합니다."""
    resolved_pnu, err = _build_pnu(sigungu_cd, bjdong_cd, ledger_type, bun, ji, pnu)
    if err or not resolved_pnu:
        return {"error": err}
    return _call_vworld_ned("ldaregList", resolved_pnu, num_of_rows, page_no)


@mcp.tool()
def get_integrated_parcel_overview(
    sigungu_cd: str,
    bjdong_cd: str,
    bun: str,
    ji: str = "0",
    plat_gb_cd: str = "0",
    ledger_type: str = "",
    num_of_rows: int = 10,
) -> dict[str, Any]:
    """동일 필지의 건축물대장 표제부와 토지임야, 용도지역지구, 개별공시지가를 한 번에 조회합니다.

    plat_gb_cd(건축물대장): 0(대지), 1(산), 2(블록)
    ledger_type(토지대장): 비워 두면 plat_gb_cd 0은 1(토지대장), 1은 2(임야대장)로 자동 변환합니다.
    ji: 기본값 0(부번 없음, 0000으로 일치 조회). 건축물대장에서 전체 부번을 보려면 빈 문자열 입력.
    """
    safe_rows = max(1, min(int(num_of_rows), 100))
    plat = str(plat_gb_cd).strip()
    ltype = str(ledger_type).strip()

    bld_result = _call_bld_api(
        "getBrTitleInfo",
        sigungu_cd,
        bjdong_cd,
        plat,
        bun,
        ji,
        safe_rows,
        1,
    )

    if not ltype:
        if plat == "0":
            ltype = "1"
        elif plat == "1":
            ltype = "2"
        else:
            land_err = {
                "error": "plat_gb_cd가 2(블록)인 경우 PNU 대장구분코드 자동 변환이 불가능합니다. ledger_type(1, 2, 8, 9)을 직접 입력해 주세요."
            }
            return {
                "query_codes": {
                    "sigungu_cd": str(sigungu_cd).strip().zfill(5),
                    "bjdong_cd": str(bjdong_cd).strip().zfill(5),
                    "plat_gb_cd": plat,
                    "ledger_type": "",
                    "bun": str(bun).strip(),
                    "ji": str(ji).strip(),
                    "pnu": None,
                },
                "building_title": bld_result,
                "land_forest_ledger": land_err,
                "land_use_attr": land_err,
                "indvd_land_price": land_err,
            }

    resolved_pnu, err = _build_pnu(sigungu_cd, bjdong_cd, ltype, bun, ji, "")
    if err or not resolved_pnu:
        land_err = {"error": err}
        return {
            "query_codes": {
                "sigungu_cd": str(sigungu_cd).strip().zfill(5),
                "bjdong_cd": str(bjdong_cd).strip().zfill(5),
                "plat_gb_cd": plat,
                "ledger_type": ltype,
                "bun": str(bun).strip(),
                "ji": str(ji).strip(),
                "pnu": None,
            },
            "building_title": bld_result,
            "land_forest_ledger": land_err,
            "land_use_attr": land_err,
            "indvd_land_price": land_err,
        }

    return {
        "query_codes": {
            "sigungu_cd": str(sigungu_cd).strip().zfill(5),
            "bjdong_cd": str(bjdong_cd).strip().zfill(5),
            "plat_gb_cd": plat,
            "ledger_type": ltype,
            "bun": str(bun).strip(),
            "ji": str(ji).strip(),
            "pnu": resolved_pnu,
        },
        "building_title": bld_result,
        "land_forest_ledger": _call_vworld_ned("ladfrlList", resolved_pnu, safe_rows, 1),
        "land_use_attr": _call_vworld_ned("getLandUseAttr", resolved_pnu, max(safe_rows, 20), 1),
        "indvd_land_price": _call_vworld_ned("getIndvdLandPriceAttr", resolved_pnu, safe_rows, 1),
    }


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=port,
        path="/mcp",
        stateless_http=True,
    )
