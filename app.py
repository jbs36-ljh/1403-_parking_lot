"""
서울시 공영 주차장 현황 웹사이트
- 서울 열린데이터광장 GetParkInfo API (주차장 안내 정보)
- 서울 열린데이터광장 GetParkingInfo API (실시간 주차대수)
"""
from flask import Flask, render_template, jsonify, request
import requests
import json
import time

app = Flask(__name__)

# ──────────────────────────────────────────────
# API 인증키 설정
# ──────────────────────────────────────────────
SEOUL_API_KEY = "7144476c536a627339397651436952"   # 서울 열린데이터광장 인증키
PUBLIC_DATA_KEY = "d695b3b809afe42bf93b2d675b8bb85095e05105c908e0500cbc71388ff9a10a"  # 공공데이터포털 인증키
SEOUL_API_BASE = "http://openapi.seoul.go.kr:8088"

# ──────────────────────────────────────────────
# 구(자치구) 목록
# ──────────────────────────────────────────────
DISTRICTS = [
    "강남구", "강동구", "강북구", "강서구", "관악구",
    "광진구", "구로구", "금천구", "노원구", "도봉구",
    "동대문구", "동작구", "마포구", "서대문구", "서초구",
    "성동구", "성북구", "송파구", "양천구", "영등포구",
    "용산구", "은평구", "종로구", "중구", "중랑구"
]

# ──────────────────────────────────────────────
# 캐싱 설정
# ──────────────────────────────────────────────
api_cache = {}
api_cache_time = {}
CACHE_DURATION = 300  # 5분 캐시

def fetch_park_info(start, end, district=""):
    """
    서울 내 공영 주차장 정보 조회 (캐시 적용)
    """
    cache_key = f"{start}_{end}_{district}"
    
    # 캐시 확인
    if cache_key in api_cache:
        if time.time() - api_cache_time[cache_key] < CACHE_DURATION:
            return api_cache[cache_key]
    
    url = f"{SEOUL_API_BASE}/{SEOUL_API_KEY}/json/GetParkInfo/{start}/{end}/"
    if district:
        url += f"?ADDR={requests.utils.quote(district)}"
    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        result = data.get("GetParkInfo", {})
        if result.get("RESULT", {}).get("CODE") != "INFO-000":
            return {"error": result.get("RESULT", {}).get("MESSAGE", "API 오류")}
        
        # 캐시 저장
        api_cache[cache_key] = result
        api_cache_time[cache_key] = time.time()
        return result
    except requests.exceptions.RequestException as e:
        return {"error": str(e)}


def fetch_realtime_parking():
    """
    실시간 주차대수 조회 (캐시 적용)
    """
    cache_key = "realtime_parking"
    
    # 캐시 확인 (1분)
    if cache_key in api_cache:
        if time.time() - api_cache_time[cache_key] < 60:
            return api_cache[cache_key]
    
    url = f"{SEOUL_API_BASE}/{SEOUL_API_KEY}/json/GetParkingInfo/1/200/"
    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        result = data.get("GetParkingInfo", {})
        if result.get("RESULT", {}).get("CODE") != "INFO-000":
            return {"error": result.get("RESULT", {}).get("MESSAGE", "API 오류")}
        
        # 캐시 저장
        api_cache[cache_key] = result
        api_cache_time[cache_key] = time.time()
        return result
    except requests.exceptions.RequestException as e:
        return {"error": str(e)}


@app.route("/")
def index():
    """메인 페이지"""
    return render_template("index.html", districts=DISTRICTS)


@app.route("/api/parking-list")
def api_parking_list():
    """
    주차장 목록 API (지도 마커 + 표 데이터)
    query params:
      - district: 자치구 필터 (없으면 전체)
      - page: 페이지 번호 (기본 1)
      - per_page: 페이지당 건수 (기본 200, 최대 200)
    """
    district = request.args.get("district", "")
    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 200)), 200)  # 최대 200건

    start = (page - 1) * per_page + 1
    end = page * per_page

    result = fetch_park_info(start, end, district)
    if "error" in result:
        return jsonify({"success": False, "message": result["error"]}), 500

    rows = result.get("row", [])
    total = result.get("list_total_count", 0)

    # 데이터 가공 (좌표 필터링 제거 - 모든 데이터 포함)
    processed = []
    for r in rows:
        lat = r.get("LAT")
        lng = r.get("LOT")  # LOT 필드 사용
        
        # 좌표 변환 시도
        has_valid_coords = False
        try:
            if lat and lat != '0.0' and lng and lng != '0.0':
                lat = float(lat)
                lng = float(lng)
                has_valid_coords = True
            else:
                lat = None
                lng = None
        except (ValueError, TypeError):
            lat = None
            lng = None
        
        processed.append({
            "id": r.get("PKLT_CD", ""),
            "name": r.get("PKLT_NM", ""),
            "address": r.get("ADDR", ""),
            "type": r.get("PKLT_KND_NM", ""),
            "lat": lat,
            "lng": lng,
            "total_spaces": int(r.get("TPKCT", 0) or 0),
            "fee_type": r.get("CHGD_FREE_NM", ""),
            "base_fee": int(r.get("PRK_CRG", 0) or 0),
            "base_time": int(r.get("PRK_HM", 0) or 0),
            "add_fee": int(r.get("ADD_CRG", 0) or 0),
            "add_time": int(r.get("ADD_UNIT_TM_MNT", 0) or 0),
            "monthly_fee": int(r.get("MNTL_CMUT_CRG", 0) or 0),
            "holiday_fee": r.get("LHLDY_NM", "무료"),
            "operating_hours": f"{r.get('WD_OPER_BGNG_TM', '00:00')[:2]}:{r.get('WD_OPER_BGNG_TM', '00:00')[2:]}~{r.get('WD_OPER_END_TM', '24:00')[:2]}:{r.get('WD_OPER_END_TM', '24:00')[2:]}",
            "phone": r.get("TELNO", "")
        })

    return jsonify({
        "success": True,
        "data": processed,
        "total": total,
        "page": page,
        "per_page": per_page
    })


@app.route("/api/realtime")
def api_realtime():
    """
    실시간 주차 현황 API (시영 주차장만)
    """
    result = fetch_realtime_parking()
    if "error" in result:
        return jsonify({"success": False, "message": result["error"]}), 500

    rows = result.get("row", [])

    # 데이터 가공
    processed = []
    for r in rows:
        try:
            processed.append({
                "id": r.get("PARKCODE", ""),
                "name": r.get("PARKNM", ""),
                "address": r.get("ADDR", ""),
                "type": r.get("PKLT_KND_NM", ""),
                "total_spaces": int(r.get("TPKCT", 0) or 0),
                "current_parked": int(r.get("PARKINGCAR", 0) or 0),
                "available": int(r.get("EMPTYCAR", 0) or 0),
                "occupancy_rate": round(float(r.get("PARKINGRATE", 0) or 0), 1),
                "fee_type": r.get("CHGD_FREE_NM", ""),
                "base_fee": int(r.get("BASF_CRG", 0) or 0),
                "base_time": int(r.get("BASF_TIME", 0) or 0),
                "add_fee": int(r.get("ADDC_CRG", 0) or 0),
                "add_time": int(r.get("ADDC_TIME", 0) or 0),
                "monthly_fee": int(r.get("PRD_AMT", 0) or 0),
                "phone": r.get("TEL", ""),
                "update_time": r.get("UPDATETIME", "")
            })
        except (ValueError, TypeError):
            continue

    return jsonify({
        "success": True,
        "data": processed
    })


@app.route("/api/stats")
def api_stats():
    """
    통계 요약 API - 첫 200건만 분석하여 빠르게 응답
    """
    result = fetch_park_info(1, 200)
    if "error" in result:
        return jsonify({"success": False, "message": result["error"]}), 500

    rows = result.get("row", [])
    total_count = result.get("list_total_count", 0)

    # 유형별 집계
    type_count = {}
    fee_count = {"유료": 0, "무료": 0}
    total_spaces_sample = 0
    district_count = {}

    for r in rows:
        knd = r.get("PKLT_KND_NM", "기타")
        type_count[knd] = type_count.get(knd, 0) + 1

        fee = r.get("CHGD_FREE_NM", "")
        if fee in fee_count:
            fee_count[fee] += 1

        total_spaces_sample += int(r.get("TPKCT", 0) or 0)

        addr = r.get("ADDR", "")
        for d in DISTRICTS:
            if d in addr:
                district_count[d] = district_count.get(d, 0) + 1
                break

    # 샘플 비율로 전체 추정
    sample_ratio = total_count / len(rows) if rows else 1
    estimated_spaces = int(total_spaces_sample * sample_ratio)

    return jsonify({
        "success": True,
        "total_parking_lots": total_count,
        "total_spaces": estimated_spaces,
        "type_breakdown": type_count,
        "fee_breakdown": fee_count,
        "district_breakdown": district_count
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
