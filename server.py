import os
from typing import Any
from urllib.parse import unquote

import requests
from fastmcp import FastMCP

BASE_URL = "https://apis.data.go.kr/1613000/BldRgstHubService"

mcp = FastMCP("building-ledger-mcp")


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

    url = f"{BASE_URL}/{operation}"
    try:
        resp = requests.get(url, params=params, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return {"error": f"API 요청 실패: {exc}"}

    try:
        return resp.json()
    except ValueError:
        return {
            "error": "JSON이 아닌 원본 응답(XML 오류 등)이 반환되었습니다.",
            "status_code": resp.status_code,
            "raw_text": resp.text[:2000],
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


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    mcp.run(
        transport="http",
        host="0.0.0.0",
        port=port,
        path="/mcp",
        stateless_http=True,
    )
