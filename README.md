# 네이버 블로그 새 글 모음

네이버 블로그 RSS를 3시간마다 확인해 글마다 요약 페이지(제목, 짧은 소개, 원문 링크)를 만들고 사이트맵을 갱신합니다.

## 처음 한 번 설정
1. 공개(public) 저장소를 만들고 이 폴더의 파일을 `main` 브랜치에 올립니다. 무료 요금제에서는 공개 저장소여야 GitHub Pages를 쓸 수 있습니다.
2. 저장소 Settings > Pages > Source를 **GitHub Actions**로 바꿉니다.
3. Actions 탭에서 "새 글 확인 및 사이트 갱신"을 열고 **Run workflow**를 누릅니다. 끝나면 사이트 주소가 표시됩니다.
4. 구글 서치콘솔에서 **URL 접두어**로 사이트 주소를 추가하고 **HTML 태그**를 골라, 받은 태그의 `content` 값을 `config.json`의 `google_verification`에 넣습니다.
5. 사이트가 다시 갱신되면 서치콘솔에서 **확인**을 누르고, Sitemaps에 `sitemap.xml`을 제출합니다.

## 바꾸기
- 블로그 추가: `config.json`의 `blogs`에 `{"id": "블로그아이디", "topic": "주제", "name": ""}` 추가. `topic`은 사이트에서 분류 이름으로 보입니다. `name`이 비어 있으면 RSS의 블로그 제목을 씁니다.
- 글 빼기: `exclude`에 `"블로그아이디-글번호"` 추가. 네이버에서 지운 글은 자동으로 빠지지 않습니다.
- 소개 직접 쓰기: `intros/README.md` 참고.

- `static/`의 파일은 사이트 루트에 그대로 올라갑니다. 구글 소유권 확인 파일이 들어 있으니 지우지 마세요.

## 테스트
`python3 -m unittest discover tests`
