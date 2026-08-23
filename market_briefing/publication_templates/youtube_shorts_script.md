# Shorts 대본

- 검토 상태: FACTS LOCKED
- 예상 길이: {{ package.editorial.shorts_script.estimated_seconds }}초
- 최대 길이: 60초

{% for item in shorts_segments %}
## {{ "%02d" | format(item.segment.sequence) }}. {{ item.segment.role }}

{{ item.transition }}

{% for fact in item.facts %}
{{ fact.text }}

{% endfor %}
{% endfor %}
