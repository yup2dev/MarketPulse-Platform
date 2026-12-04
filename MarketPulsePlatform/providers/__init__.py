"""데이터 소스.

    models/<provider>/                   provider 하나 = 폴더 하나
        __init__.py                        <provider>_provider = Provider(...)
        <모델>.py                          <P><모델>QueryParams · <P><모델>Data · <P><모델>Fetcher (core/standard_models 의 표준을 상속)
        utils/helpers.py                   함수
    process_models/<도메인>/<가공>.py    가공용 Data — 원본 표준 Data 행 + 칸마다 함수

경로는 저절로 생긴다 — 등록 이름 그대로 /api/data/{provider}/{모델} · 가공은 /api/data/{원본 provider}/{가공 이름} (app/api/data.py).
의존 규칙: core(common · abstract · standard_models)만 import 한다. core.query · app · worker 는 모른다 — exe 에 같이 실리기 때문이다.
"""
