# Incident Action Catalog

`configs/incident_action_catalog.example.json`은 운영 runbook과 Dashboard 조치 센터가
공유하는 단일 incident 해석 계약이다.

각 action은 다음을 고정한다.

```text
trigger code
한국어 제목, 원인, 영향
운영자 확인 항목
복구 단계
자동화 허용 수준
사용자 승인 필요 여부
금지 조치
적용 브리핑 범위
```

자동화 수준:

```text
read_only: 상태와 artifact만 조회
dry_run_only: 실제 Telegram 없이 재현·검수 가능
operator_approval: IAM, production 발송, 재발송 등 명시 승인 필요
```

Dashboard는 임의로 원인 문구나 복구 명령을 생성하지 않고 이 catalog를 표시 규칙으로
사용한다. catalog에는 executable command, secret, token, credential path를 넣지 않는다.
운영 절차의 상세 순서는 `RUNBOOK.md`를 따른다.
