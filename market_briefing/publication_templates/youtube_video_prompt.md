# 외부 영상 도구용 사실 잠금 프롬프트

## 고정 규칙

- 이 문서는 검토용 프롬프트이며 영상을 생성하거나 업로드하지 않습니다.
- 아래 exact narration과 on-screen text만 사용하세요.
- 새 숫자나 판단을 만들지 마세요.
- 투자 권유, 목표가, 손절가, 포트폴리오 비중을 추가하지 마세요.
- 장면 순서와 출처·고지를 유지하세요.

## 제목 후보

{% for title in package.editorial.title_candidates -%}
- {{ title }}
{% endfor %}

## 썸네일 문구 후보

{% for title in package.editorial.thumbnail_candidates -%}
- {{ title }}
{% endfor %}

## 장면 지시

{% for item in scenes %}
### {{ item.scene.scene_id }}

- segment: {{ item.scene.segment_id }}
- role: {{ item.segment.role }}
- B-roll category: {{ item.scene.broll_category }}
- chart data refs: {% if item.scene.chart_data_refs %}{{ item.scene.chart_data_refs | join(", ") }}{% else %}없음{% endif %}
- exact narration:
{% for fact in item.facts %}  - {{ fact.text }}
{% endfor %}
{% endfor %}
## 출처

{% for source in package.editorial.source_labels -%}
- {{ source }}
{% endfor %}

## 고지

{{ package.editorial.disclosure }}
