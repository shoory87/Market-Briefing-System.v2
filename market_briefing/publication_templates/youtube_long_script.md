# 장문 영상 대본

- 검토 상태: FACTS LOCKED
- 예상 길이: {{ package.editorial.long_script.estimated_seconds }}초
- 영상 생성·업로드: 실행하지 않음

## 제목 후보

{% for title in package.editorial.title_candidates -%}
{{ loop.index }}. {{ title }}
{% endfor %}

## 썸네일 문구 후보

{% for title in package.editorial.thumbnail_candidates -%}
{{ loop.index }}. {{ title }}
{% endfor %}

## 챕터

{% for chapter in package.editorial.chapters -%}
- {{ chapter.timecode }} {{ chapter.title }}
{% endfor %}

## 내레이션

{% for item in long_segments %}
### {{ item.chapter.timecode }} {{ item.chapter.title }}

{{ item.transition }}

{% for fact in item.facts %}
{{ fact.text }}

{% endfor %}
{% endfor %}
## 영상 설명

{{ package.editorial.description }}

## 고정 댓글

{{ package.editorial.pinned_comment }}

## 출처

{% for source in package.editorial.source_labels -%}
- {{ source }}
{% endfor %}

## 고지

{{ package.editorial.disclosure }}
