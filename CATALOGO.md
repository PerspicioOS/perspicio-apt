# Aplicativos nativos da PStore

Para incluir um aplicativo, cadastre o repositório em `conf/repositories.list` conforme o fluxo normal de sincronização. Use o mesmo nome para o repositório, o pacote Debian e o arquivo `/usr/share/applications/<pacote>.desktop` (sem a extensão). O lançador deve ser um arquivo regular UTF-8 de até 64 KiB, do tipo Application, visível, com Name e Exec. Use um nome de até 80 caracteres e uma descrição curta em português no primeiro parágrafo do campo Description do pacote (primeira linha de até 512 caracteres). Evite sinais de menor e maior no nome e de menor na descrição.

A sincronização lê o lançador do pacote selecionado pelo reprepro sem instalar ou executar o aplicativo. Gera um DebOverride temporário com X-PStore-Name, confere a exportação em Packages e mantém o fluxo de assinatura existente. Os arquivos .deb permanecem intactos. O campo X-PStore-Name é reservado ao gerador. Não o inclua no controle do pacote.

Após a atualização das listas do APT e a próxima consulta da PStore, o aplicativo entra na seção de nativos. As versões e a disponibilidade continuam sob controle do PackageKit. A loja mantém os dados dos aplicativos originais quando o índice está ausente. Novos aplicativos usam um ícone genérico até a instalação e depois o ícone do tema com o nome do pacote.
