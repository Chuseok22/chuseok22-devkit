---
name: naver-receipt-review
description: "영수증 사진, 매장 사진, 짧은 메모를 받아 네이버 플레이스에 영수증 리뷰를 작성하고 리뷰 링크를 돌려줄 때 사용한다. 예: '이 영수증으로 네이버 리뷰 써줘', '영수증 리뷰 이벤트 링크 필요해'. Use when the user sends a receipt photo, store photos and a short note and wants a Naver Place receipt review written and its permalink returned. ego-browser가 필요하고 네이버 로그인은 사용자가 직접 한다."
---

# 네이버 영수증 리뷰 작성

영수증, 사진, 메모를 받아 ego-browser로 네이버 모바일 웹(`m.place.naver.com`)에서 영수증 리뷰를 쓰고 **리뷰 고유 링크**를 돌려준다. 사용자는 이 링크를 영수증 리뷰 이벤트에 제출한다. 사용자의 언어로 대화한다.

**게시 전에 사용자 확인을 받지 않는다.** 화면을 확인하며 끝까지 진행해 등록하고, 문제가 생기면 그 자리에서 멈춘다(아래 "멈추는 경우").

## 준비

- **ego-browser가 필요하다.** `ego-browser --version`이 동작해야 한다. 네이버 로그인은 사용자가 직접 한다. 로그인돼 있지 않으면 사용자에게 로그인을 요청하고, 자격증명은 받지도, 저장하지도 않는다.
- ego lite 업데이트 알림이 떠도 작업 중에 `ego-browser upgrade`를 실행하지 않는다. 필요하면 사용자에게 먼저 묻는다.
- 한 번에 리뷰 하나씩 처리한다. 영수증이 여러 장이면 한 건을 끝내고 링크를 돌려준 뒤에 다음 건으로 넘어간다. 병렬로 돌리지 않는다.

## 입력

| 항목 | 설명 |
|---|---|
| 영수증 사진 | 로컬 파일의 **절대경로**. 방문 인증에만 쓰고 리뷰에는 첨부하지 않는다. |
| 매장 사진 | 로컬 파일의 절대경로 목록. 없으면 묻지 않고 사진 없이 쓴다. |
| 메모 | 맛, 서비스, 분위기 등 사용자가 남기고 싶은 말. 없어도 된다. |
| 이벤트 요구 문구 | 선택. 이벤트가 요구하는 문구나 해시태그를 사용자가 메시지에 같이 보냈을 때만 쓴다. |

사진이 파일 경로로 오지 않으면(앱에서 첨부한 이미지 등) 어디에 저장돼 있는지 확인한 뒤 절대경로로 다룬다.

## 흐름

핵심은 **화면을 단계마다 나눠 보지 않고, 확인된 선택자로 한 번에 이어서 실행하는 것**이다. 라운드는 두 번이면 된다. 키워드 목록은 매장 업종마다 달라서 방문 인증을 끝낸 화면에서 읽어야 하므로, 라운드 1은 거기까지, 라운드 2는 입력부터 링크까지다. 모든 화면과 입력 방법은 2026-12-19 실제 등록으로 확인했다. 사진 첨부만 아직 실행해 보지 못했다(맨 아래).

### 1. 영수증에서 읽을 것

영수증 사진에서 다음을 읽는다.

- **상호와 지점.** 지점이 여럿이라 애매하면 임의로 고르지 말고 사용자에게 묻는다.
- **승인 일시.** 날짜와 시각을 `YYYYMMDD`와 `HH:MM`(24시간)으로 만든다. 날짜가 오늘이 아니어도 영수증 값을 그대로 쓴다. 날짜나 시각을 읽을 수 없으면 사용자에게 묻는다.

### 2. 공통 머리

두 라운드 스크립트 맨 앞에 같은 머리를 둔다. **에뮬레이션은 라운드(스크립트 실행)가 바뀌면 풀리므로** 라운드마다 다시 적용한다. 데스크톱 브라우저로는 "방문 인증은 모바일 환경에서만 가능합니다"로 막힌다.

```js
const NAME = "naver-receipt-review";
const UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";
async function emulate(page) {
  await page.cdp("Emulation.setUserAgentOverride", { userAgent: UA, platform: "iPhone", acceptLanguage: "ko-KR,ko;q=0.9" });
  await page.cdp("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 3, mobile: true });
  await page.cdp("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
}
const waitUrl = (page, part, ms) =>
  page.waitForFunction((p) => location.href.includes(p), part, { timeout: ms });
```

스크립트 본문은 `try { ... } catch (error) { console.log(await page.snapshot()); throw error; }`로 감싼다. 어디서든 막히면 그 화면을 남기고 멈춘다.

### 3. 라운드 1: 방문 인증

```js
const RECEIPT_PATH = "/absolute/path/receipt.jpg";
const STORE_NAME = "영수증 상호";
const VISIT_DATE = "20261219";   // 승인 일시의 날짜
const VISIT_TIME = "19:43";      // 승인 일시의 시각

const task = await createTaskSpace(NAME);
const page = task.page("p1");
await emulate(page);
try {
  await page.goto("https://m.place.naver.com/my/checkin");
  if ((await page.url()).includes("nid.naver.com")) {
    await task.handOff();   // 로그인은 사용자가 한다
    throw new Error("네이버 로그인이 필요해요");
  }

  // 영수증 업로드: 파일 선택창은 클릭 전에 걸어 둔다
  const chooserPromise = page.waitForFileChooser({ timeout: 10000 });
  await page.click("loc=role:button[name='영수증']");
  await (await chooserPromise).setFiles(RECEIPT_PATH);
  await waitUrl(page, "/my/visit/new", 30000);

  // 매장이 하나로 특정되고 영수증 상호와 같은지 확인한다
  if (!(await page.url()).includes("matched=single")) throw new Error("매장이 하나로 특정되지 않았어요");
  if (!(await page.evaluate((name) => document.body.innerText.includes(name), STORE_NAME))) {
    throw new Error("인증된 매장이 영수증 상호와 달라요");
  }

  // 방문 일시: 날짜는 타이핑, 시간 입력창은 화면 밖(1x1)이라 값을 직접 넣는다
  await page.focus("input[type=date]");
  await page.keyboard.type(VISIT_DATE);
  await page.evaluate((time) => {
    const input = document.querySelector("input[type=time]");
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, time);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }, VISIT_TIME);
  await page.waitForFunction(() => document.body.innerText.includes("다녀오셨네요"), undefined, { timeout: 5000 });
  await page.click("loc=role:button[name='이 장소가 맞아요']");

  // 리뷰 작성 화면. 앱 안내 팝업이 뜨면 모바일 웹으로 계속한다
  await waitUrl(page, "/my/review/new/visit/", 30000);
  await page.waitForSelector("css:button[aria-label='5점']", { timeout: 20000 });
  if (await page.evaluate(() => document.body.innerText.includes("모바일 웹으로 볼게요"))) {
    await page.click("loc=role:button[name='모바일 웹으로 볼게요']");
  }

  // 고를 수 있는 키워드를 읽는다
  console.log(await page.evaluate(() =>
    [...document.querySelectorAll("input[type=checkbox]")]
      .map((box) => box.closest("li")?.innerText.trim())
      .filter((label) => label && !label.includes("키워드가 없어요"))));
} catch (error) {
  console.log(await page.snapshot());
  throw error;
}
```

### 4. 리뷰 문구, 별점, 키워드 정하기

라운드 1이 출력한 키워드 목록을 보고 정한다.

- **키워드:** 문구와 어긋나지 않는 긍정 키워드를 3개 고른다(화면 허용은 1~5개). 목록에 보이는 것만 쓴다. 사용자가 개수나 성향을 따로 말하면 그것을 따른다.
- **별점:** 기본 5점. 메모가 부정적이면 문구와 맞춘다.
- **문구:** 두세 문장으로 쓴다.
  - 영수증에 보이는 사실, 메모에 있는 내용, 고른 키워드와 맞는 내용만 쓴다.
  - "맛있게 먹었다", "만족스러웠다" 같은 무난한 일반 표현은 써도 된다.
  - 구체적인 맛, 서비스, 웨이팅, 가격 평가는 메모나 고른 키워드에 있을 때만 쓴다.
  - 톤은 담백한 "~했어요" 체로 한다.
  - 이벤트 요구 문구와 해시태그를 받았으면 그대로 넣는다. 받지 않았으면 영수증의 상호와 업종에서 뽑은 해시태그 두세 개를 끝에 붙인다.

### 5. 라운드 2: 입력, 등록, 링크

공통 머리를 다시 붙이고 이어서 실행한다.

```js
const STARS = 5;
const KEYWORDS = ["키워드1", "키워드2", "키워드3"];
const PHOTOS = [];   // 매장 사진 절대경로. 영수증 사진은 넣지 않는다
const REVIEW_TEXT = "문구\n\n#해시태그1 #해시태그2";

const task = await useTaskSpace(NAME);
const page = task.page("p1");
await emulate(page);
try {
  await page.click(`css:button[aria-label='${STARS}점']`);
  for (const keyword of KEYWORDS) await page.click(`text=${keyword}`);
  const checkedCount = await page.evaluate(() =>
    [...document.querySelectorAll("input[type=checkbox]")].filter((box) => box.checked).length);
  if (checkedCount !== KEYWORDS.length) throw new Error("키워드 선택이 의도와 달라요");

  await page.click("loc=role:button[name='다음']");
  await page.waitForSelector("css:textarea[name='review_txt']", { timeout: 15000 });
  if (PHOTOS.length > 0) await page.setInputFiles("input[type=file]", PHOTOS);
  await page.fill("css:textarea[name='review_txt']", REVIEW_TEXT);

  await page.click("loc=role:button[name='등록']");   // 등록은 이 한 번뿐이다
  await waitUrl(page, "/my/review/complete/", 30000);

  // 완료 화면의 리뷰 카드를 열면 공유용 링크가 된다
  await page.click(`text=${REVIEW_TEXT.slice(0, 20)}`);
  await waitUrl(page, "/reviewfeed?reviewId=", 15000);
  console.log("REVIEW_LINK", await page.url());
} catch (error) {
  console.log(await page.snapshot());
  throw error;
}
```

- 별점은 선택되면 버튼 이름이 "5점 선택됨"으로 바뀐다.
- 키워드는 항목 이름을 누르면 체크된다.
- 등록 직후 MY플레이스 목록과 "리뷰 N" 숫자는 한참 뒤에야 반영돼서 **등록 확인에 쓰지 않는다.** 완료 화면(`/my/review/complete/`)으로 넘어갔는지를 기준으로 한다.
- 링크 형식은 `https://m.place.naver.com/my/<회원ID>/reviewfeed?reviewId=<리뷰ID>`다. 사용자에게 돌려주기 전에 `reviewId`가 들어 있는지 본다.

### 6. 보고

링크를 확인하면 **새 라운드에서** `task.finish({ keep: [] })`를 호출한 뒤 보고한다. 보고에는 다음을 넣는다.

- **리뷰 링크**
- 등록한 문구, 별점, 키워드, 첨부한 사진 수
- MY플레이스 목록 반영이 늦을 수 있다는 한 줄

캡처는 필요 없다.

## 멈추는 경우

아래 중 하나라도 생기면 **다시 시도하지 않고, 돌아가는 길도 찾지 않고** 멈춘다. 이 스크립트의 `catch`가 현재 화면 `snapshot()`을 남긴다. 무엇이 일어났는지 사용자에게 알리고 끝낸다. 멈춘 작업 공간은 `finish`하지 않고 둔다.

- 로그인 화면, 캡차, 추가 인증이 뜬다.
- 영수증 인증이 넘어가지 않거나, 매장이 하나로 특정되지 않거나, 인증된 매장이 영수증 상호와 다르다.
- 모바일 환경 안내로 막히거나, 화면이나 선택자가 예상과 다르다.
- 키워드가 의도한 개수로 선택되지 않는다.
- 등록을 눌렀는데 완료 화면으로 넘어가지 않는다. **등록은 한 번만 누르고 다시 누르지 않는다.** 같은 리뷰가 두 번 올라갈 수 있으므로 사용자가 MY플레이스에서 올라갔는지 확인하게 한다.
- 사용자가 직접 제어를 가져가거나 작업을 끝냈다.

로그인, 캡차, 추가 인증은 풀지 않고 `await task.handOff()`로 제어권을 넘겨 사용자에게 해 달라고 알린다. 사용자가 끝났다고 하면 `takeOverTaskSpace(NAME)`로 이어 가고 에뮬레이션을 다시 적용한다. 방문 인증 전에 멈췄다면 라운드 1을 처음부터 다시 실행해도 중복되지 않는다.

## 하지 않는 것

- 영수증, 사진, 메모에 없는 내용을 지어내지 않는다.
- 로그인 정보나 인증 정보를 받거나 저장하지 않는다.
- 캡차와 추가 인증을 자동으로 풀지 않는다.
- 이벤트 응모 자체는 하지 않는다. 링크를 돌려주는 데서 끝난다.
- 속도를 위해 `page.screenshot()`을 쓰지 않는다. 렌더 대기로 실패할 수 있고, 위 흐름은 `snapshot()`만으로 충분하다.

## 아직 확인하지 못한 것

첫 실사용 뒤에 이 skill을 갱신한다.

1. 매장 사진 첨부(`PHOTOS`). 파일 입력은 화면에 있지만 실제로 올려 보지 않았다.
2. 위 두 라운드 스크립트를 하나로 묶어 끝까지 실행한 결과. 각 단계는 따로 실행해 확인했다.
3. 등록한 리뷰 링크가 로그인 없이도 열리는지. 2026-12-18 시험에서는 열렸다.
