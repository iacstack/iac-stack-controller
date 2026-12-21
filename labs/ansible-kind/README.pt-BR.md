# Primeiro Nginx com Ansible no Kind

O IaC Stack dispara um workflow no Argo; o Ansible cria o ConfigMap com
uma página. O Nginx monta o ConfigMap e serve a página por HTTP. O primeiro
exercício termina aí. Tudo roda num cluster local descartável, com o IaC Stack
v0.3.0 publicado. Não precisa de conta cloud, EC2, SSH nem de aplicar Terraform.

[Read in English](README.md)

## 1. Baixe o lab

Tenha o Docker rodando e acessível ao seu usuário, além de Git, Python 3 com
`venv`, Kind, kubectl e Helm no `PATH`. Na primeira execução, o lab baixa
imagens, charts Helm e bibliotecas Python. Essas ferramentas precisam estar
instaladas antes; o roteiro não usa `sudo`, não instala pacotes no sistema
operacional e não depende do kubeconfig que você já usa.

```bash
git clone --depth 1 --branch lab/ansible-kind \
  https://github.com/iacstack/iac-stack-controller.git iacstack-ansible-lab
cd iacstack-ansible-lab
python3 -m venv .venv
. .venv/bin/activate
python -m pip install PyYAML==6.0.3
```

Use o clone em vez de baixar um ZIP ou copiar um arquivo isolado: o lab grava
a revisão do Git na IaCStack e reaproveita os scripts de teste do repositório.

## 2. Veja sua primeira página

```bash
python labs/ansible-kind/run.py
```

Procure por `PASS create` e `PASS HTTP contains managed-by-ansible`. O
script cria um kubeconfig isolado, instala o Argo e o controller publicado e
envia uma IaCStack em `platform-system`. O Argo executa
[o playbook](playbook.yaml) com uma ServiceAccount própria em `argo-workflows`.
O playbook cria o ConfigMap; o roteiro instala o Deployment do Nginx e confere
a resposta HTTP dentro do Pod. Ao terminar, o cluster é removido por padrão.

Quer ver a página no navegador? Rode novamente com `--keep-cluster`. Copie
o comando `kubectl port-forward` que o script imprime e abra
`http://127.0.0.1:8080`. O encaminhamento aceita conexões apenas na sua máquina.
Pare com Ctrl+C e execute o `kind delete cluster` impresso para limpar.
Não compartilhe o kubeconfig do lab.

## 3. Opcional: corrija um desvio e prove que repetir não muda nada

```bash
python labs/ansible-kind/run.py --profile full
```

O comando cria outro cluster e repete o primeiro exercício. Depois altera
a página e confirma que a resposta HTTP exibe `manually-drifted`. Um
`IaCStackReconcileRequest` dispara o playbook para corrigir o desvio. Procure
por `PASS repair` e, na solicitação seguinte, `PASS noop`. O teste confere
que o Nginx volta a servir o conteúdo sem reiniciar e que a última execução
não altera a versão do ConfigMap no Kubernetes.

## Escopo e diagnóstico

- Você pode informar a versão estável publicada com `--release v0.3.0` ou
  trocar o local dos logs de falha com `--diagnostics ./lab-logs`. Use
  `--help` para ver todas as opções.
- O alias do workflow não exige **aprovação** neste lab descartável. A
  ServiceAccount pode criar ConfigMaps no namespace de execução, mas só
  pode consultar e editar o ConfigMap demonstrado. O teste confirma que ela
  não pode criar ConfigMaps noutro namespace nem criar Secrets. Não reutilize
  essa configuração de aprovação num ambiente compartilhado.
- Se o teste não começar, confira se Docker, Kind, kubectl e Helm estão
  disponíveis. Em falhas do workflow, o script imprime condições da stack,
  um trecho do log do Pod e grava diagnósticos do cluster local. Não houve
  validação na AWS.
