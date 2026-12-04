"""가공용 Data — provider 가 받아 온 표준 모델 행에서 칸마다 함수로 값을 만든다. 서버에서만 돈다.

    process_models/<도메인>/<모델>.py    경로는 저절로 — /api/data/<원본 provider>/<모델> (이름 = 클래스 이름 - Data)
        <모델>Data(ProcessData)
            __source__     = 가공할 표준 모델의 Data      (provider 선택지 · 파라미터는 이 원본의 것)
            __calc_dict__  = {"칸": 함수, …}              (없는 칸은 원본의 같은 이름 칸 그대로)
        가공 함수 — 순수 함수. 인자 이름으로 받는다: row · prev · first · rows · i · query

어디에 둘까
  fetcher(extract)   간단한 가공 — 응답 꺼내기 · 합치기 · 정렬 · 거르기 · 기본값 · 그 소스만의 계산
  여기               로직을 태우는 가공 — 여러 provider 에 같이 쓰는 파생 값 · 업무 규칙 · 서버에만 둘 계산

의존 규칙: providers 와 같다 — core.abstract · core.common · core.standard_models 만 import 한다.
"""
