# Instagram予報自動投稿

GitHub Actionsで毎日3時（日本時間）に、明日から14日先までの予報画像を生成し、Instagramへ投稿します。当日の独自予測は掲載せず、公式情報を案内します。14日先などの予報が揃わない日は「データなし」と表示します。Actionsの予約実行は遅れる場合があり、毎時ちょうどは混雑しやすいため、3時ちょうどの投稿は保証されません。

## 投稿の流れ

1. 定期実行で最新のECMWF IFS予報を取得します。
2. 日ごとの天気と「飛ぶ期待度：高め／中程度／低め」をまとめた1080×1350ピクセルのJPEG画像を生成します。
3. GitHub Pagesで画像を公開します。
4. Instagram Graph APIでメディアを作成し、投稿します。
5. 投稿が成功した日本の日付を`data/instagram_last_posted_date.txt`に記録し、同じ日の再実行による重複投稿を抑止します。

投稿画像の気球写真はイメージです。サイトの気球写真とは別に管理しています。

画像とキャプションでは、期待度が確率ではなく、試験モデルによる相対評価であることを説明します。画像には期待度の凡例と予報の取得日時（日本時間）を示し、過去検証の精度と公式発表を確認する案内も表示します。

## Instagramからサイトへの誘導

Instagramのフィード投稿では、キャプションやコメントに書いたURLは通常タップできません。投稿画像とキャプションには「プロフィールのリンクから」と案内し、プロフィールに設定したリンクからサイトへ誘導します。

プロフィールの **プロフィールを編集 → リンク（外部リンク／ウェブサイト）** に、次のURLを設定してください。

`https://okabesh.github.io/sakai-balloon-site/?utm_source=instagram&utm_medium=social&utm_campaign=daily_forecast`

UTMパラメーターにより、アクセス解析に同意した訪問をGA4でInstagram経由として判別できます。ストーリーズから誘導する場合は、投稿にリンクスタンプを追加してください。現在の自動投稿はフィード投稿のみで、ストーリーズへの投稿やリンクスタンプ設定は行いません。

## InstagramアカウントとAPIの設定

連携済みのInstagramプロアカウントとFacebookページを使用する前提です。Facebook Loginを使う場合は、以下を設定してください。

1. Meta開発者アプリでFacebook Login for Businessを設定します。
2. 連携ページ／アカウントに`instagram_basic`、`instagram_content_publish`、`pages_show_list`、`pages_read_engagement`の権限を許可します。アプリやページの状態によっては、Metaのアプリレビューまたはページ公開の認証が必要です。
3. ページの`instagram_business_account`フィールドからInstagramプロアカウントIDを取得します。
4. 必要な権限を持つ長期ページアクセストークンを用意します。固定の有効期限がない場合でも、アカウントやページのアクセス権変更などで無効になることがあります。
5. GitHubリポジトリの **Settings → Secrets and variables → Actions → New repository secret** で、次のシークレットを登録します。
   - `INSTAGRAM_USER_ID`：InstagramプロアカウントID
   - `INSTAGRAM_ACCESS_TOKEN`：必要な権限を持つページアクセストークン

アクセストークンをソースコード、Issue、チャットに貼り付けたり、コミットしたりしないでください。シークレットが未設定の場合、サイトは公開されますがInstagram投稿はスキップされ、Actionsの実行結果に通知されます。投稿に失敗した場合はActionsのログを確認し、Metaの権限やトークンを修正してから再実行してください。

## 手動実行と確認

リポジトリの **Actions → Publish balloon website → Run workflow** から、サイトを手動更新できます。Instagram投稿は通常の手動実行では行いません。テスト投稿を行う場合は、入力 **Instagramに公開投稿する（テスト投稿）** をオンにしてください。オンにすると、その日の予報をInstagramへ公開します。投稿日の重複記録により、同じ日本日付の再実行では通常、二重投稿しません。

同じ日に再投稿したい場合のみ、さらに **投稿済みでも再投稿する（重複投稿に注意）** をオンにしてください。これは公開投稿となり、通常の定期投稿では重複防止が引き続き有効です。

## 注意事項

- 投稿時にInstagramが取得できるよう、JPEG画像は公開URLで配信する必要があります。
- 画像は毎朝、最新の予報から作り直します。予報や期待度は更新により変わる場合があります。
- サイトと同じ1〜14日前モデルを使い、予報runから対象日までの時間に最も近いモデルを選びます。同距離の場合は短いリードを選び、範囲外やrun時刻を確認できない場合は「算出不可」とします。
- モデルの過去検証は00 UTC runのみで、他の初期化時刻のrunへの適用精度は未検証です。
- モデルのスコアは確率として較正されていません。「高め」は運休スコア0.4未満、「中程度」は0.4以上0.6未満、「低め」は0.6以上の相対評価区分です。
- サイトとInstagramは非公式の試験的な情報です。運行状況は必ず運営者の公式発表をご確認ください。

参考資料：[Instagramコンテンツ公開](https://developers.facebook.com/documentation/instagram-platform/content-publishing)、[Instagramメディアエンドポイント](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)、[長期Facebookアクセストークン](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived)
