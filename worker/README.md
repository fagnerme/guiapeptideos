# Worker de lembretes push

Este Worker é opcional e não está publicado. O app só envia dados depois que a pessoa ativa os lembretes com o app fechado. O servidor recebe a inscrição push do navegador e uma lista de instantes UTC futuros; não recebe nomes, doses, observações ou conteúdo dos protocolos. O Worker usa KV com expiração máxima de 30 dias desde a última sincronização, envia uma notificação genérica e remove cada horário processado.

A agenda é renovada quando o app é aberto, quando um protocolo é salvo e a cada 12 horas enquanto a página permanece aberta. Se o fuso horário mudar, abra o app para recalcular os instantes. Push é best-effort: o cron verifica a agenda a cada minuto, descarta horários com mais de dois minutos de atraso e não substitui um calendário nem um lembrete confiável.

## Provisionar

1. Instale as dependências em `worker/`:

   ```powershell
   Set-Location worker
   npm install
   npm run generate-vapid
   ```

   O gerador imprime uma chave pública e uma privada. Copie a privada diretamente para o segredo Cloudflare e não a salve no repositório:

   ```powershell
   npx wrangler secret put VAPID_PRIVATE_KEY
   ```

   Copie a chave pública para `VAPID_PUBLIC_KEY` em `wrangler.toml`.

2. Crie o namespace KV e copie o ID retornado para `id` em `wrangler.toml`:

   ```powershell
   npx wrangler kv namespace create PUSH_STORE
   ```

   Escolha também um `namespace_id` numérico exclusivo para o binding `PUSH_RATE_LIMIT` em `wrangler.toml`. O limite inicial é 20 alterações por minuto por endereço IP; o Cloudflare usa esse endereço somente para aplicar a limitação, sem gravá-lo no KV ou nos logs do Worker. O limite é aproximado e pode variar entre locais da rede.

3. Confira `ALLOWED_ORIGIN` em `wrangler.toml` (deve corresponder exatamente à origem publicada do site) e publique:

   ```powershell
   npm run deploy
   ```

4. Copie a origem `https://…workers.dev` exibida pelo Wrangler para o `content` de `<meta name="push-api">` em `meus-protocolos.html`. O build valida a URL HTTPS e adiciona somente essa origem à diretiva `connect-src` da CSP:

   ```powershell
   Set-Location ..
   python tools\build.py
   ```

   Publique as alterações do site depois de conferir o build. A configuração inicial mantém a URL vazia, portanto não há chamadas ao Worker antes da publicação e da ativação explícita pela pessoa usuária.

## Dados e segurança

- KV guarda apenas a inscrição técnica, os timestamps futuros e o vencimento. Cada atualização renova o TTL por até 30 dias; o cron preserva o vencimento original ao limpar horários.
- Desativar pelo app solicita remoção imediata no KV e cancela a inscrição no navegador. Se os dados locais forem apagados antes, o TTL remove o registro remoto em até 30 dias.
- As rotas aceitam somente a origem publicada configurada, JSON limitado, endereços de serviços push HTTPS conhecidos e os campos estritos de inscrição/horários. Há limitação de requisições e a URL da inscrição não é escrita nos logs.
- A entrega usa VAPID e criptografia Web Push RFC 8291/8292 por [`@mmmike/web-push`](https://github.com/MMMikeM/web-push), pacote MIT com implementação baseada em Web Crypto e teste vetorial RFC.
- O cron percorre as inscrições no KV uma vez por minuto; esta configuração é adequada para o volume inicial pequeno. O Cloudflare KV é eventualmente consistente, então o sistema não promete horário exato, entrega única ou recuperação de toda falha temporária.

